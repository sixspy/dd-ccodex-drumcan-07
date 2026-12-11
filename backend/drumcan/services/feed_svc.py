"""投喂与预览的入口。预览不落库，投喂才写册或写匣。

甲路径口径：判定与落笔在同一把写锁里走完，同一标识同一序号的并发帧
只有一个能判成正式册；后来者拿到的是可读的拒写或重传回执，不会双写。
"""

from __future__ import annotations

import sqlite3
import threading

from drumcan.services.decode_svc import judge
from drumcan.services.guard_svc import bump_retry, commit_folio
from drumcan.services.scrap_svc import write_scrap

# 判定读库、落笔写库分属两段，不串起来就会让并发帧都判成“下一格”双双入册。
# 单进程一把锁足矣；跨进程的兜底是库里的唯一索引，撞了按重判处理，不抛 500。
_FEED_LOCK = threading.RLock()


def _slim(report: dict, keep_stream: bool) -> dict:
    data = dict(report)
    wire = dict(data.get("wire") or {}) if data.get("wire") else None
    if wire is not None and not keep_stream:
        wire.pop("dynamic_stuffed", None)
        wire.pop("fields", None)
    data["wire"] = wire
    if not keep_stream:
        data.pop("cut_watch", None)
    return data


def _dispatch(conn, report: dict, operator_name: str, allow_replay: bool = True) -> dict:
    if report["disposition"] == "retry":
        bumped = bump_retry(conn, int(report["retry_folio_id"]))
        return {
            "ok": True,
            "disposition": "retry",
            "would": "retry",
            "persisted": True,
            "folio_id": bumped["folio_id"],
            "scrap_id": None,
            "retry_count": bumped["retry_count"],
            "received_ms": bumped["received_ms"],
            "report": _slim(report, False),
        }
    if report["disposition"] != "folio":
        scrap_id = write_scrap(conn, report, operator_name)
        return {
            "ok": True,
            "disposition": "scrap",
            "would": "scrap",
            "persisted": True,
            "folio_id": None,
            "scrap_id": scrap_id,
            "report": _slim(report, False),
        }
    try:
        folio_id = commit_folio(conn, report, operator_name)
    except sqlite3.IntegrityError:
        # 唯一索引兜底被触发（跨进程并发或锁外写入）：回滚后按最新库态重判一次，
        # 同载荷变重传、异载荷变可读拒写，绝不把冲突页硬塞进正式册。
        _rollback_quietly(conn)
        if not allow_replay:
            raise
        return _dispatch(conn, judge(conn, _replay_body(report)), operator_name, allow_replay=False)
    return {
        "ok": True,
        "disposition": "folio",
        "would": "folio",
        "persisted": True,
        "folio_id": folio_id,
        "scrap_id": None,
        "report": _slim(report, False),
    }


def _rollback_quietly(conn) -> None:
    try:
        conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


def _replay_body(report: dict) -> dict:
    """从判定报告还原出足够重判的投喂字段。"""
    arb = report.get("arbitration") or {}
    return {
        "channel": report.get("channel") or "",
        "arbitration_hex": arb.get("hex") or "",
        "extended": bool(arb.get("extended")),
        "brs": (report.get("brs") or {}).get("control"),
        "brs_data": (report.get("brs") or {}).get("data_phase"),
        "esi": (report.get("esi") or {}).get("bit"),
        "dlc": (report.get("dlc") or {}).get("code"),
        "payload_hex": report.get("payload_hex") or "",
        "remote": bool((report.get("remote") or {}).get("remote")),
        "sequence": (report.get("sequence") or {}).get("value"),
        "ecu_name": report.get("ecu_name") or "",
        "nominal_bitrate": report.get("nominal_bitrate"),
        "data_bitrate": report.get("data_bitrate"),
        "fd": report.get("fd", True),
    }


def ingest(conn, body: dict, operator_name: str, persist: bool) -> dict:
    if not persist:
        report = judge(conn, body)
        return {
            "ok": True,
            "disposition": "preview",
            "would": report["disposition"],
            "persisted": False,
            "folio_id": None,
            "scrap_id": None,
            "report": _slim(report, True),
        }
    with _FEED_LOCK:
        report = judge(conn, body)
        return _dispatch(conn, report, operator_name)
