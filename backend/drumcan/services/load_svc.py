"""总线负载板。灯色由占用时间相对门槛决定，越阈不会改报平稳。

独占负载栏：每个仲裁标识只挂一台独占电控，占用从正式册页在窗口内的
位时长算出；被拒的挑战者只记拒写次数，永远不会被标成独占在线。
"""

from __future__ import annotations

import json

from drumcan.canfd.cuts import watch
from drumcan.canfd.loadmath import board_row
from drumcan.canfd.timing import inspect_channel
from drumcan.canfd.wire import occupancy_us
from drumcan.config import load_window_ms
from drumcan.services.attribution_svc import CONTENTION_REASONS, attribution_rows
from drumcan.services.registry_svc import list_channels


def _window_edge(conn, channel: str) -> int:
    edge = conn.execute(
        "SELECT COALESCE(MAX(at_ms), 0) AS m FROM occupancy WHERE channel = ?",
        (channel,),
    ).fetchone()
    return int(edge["m"])


def _window_rows(conn, channel: str, window_ms: int) -> list[dict]:
    right = _window_edge(conn, channel)
    left = right - window_ms
    rows = conn.execute(
        """
        SELECT channel, nom_bits, dat_bits, nominal_bitrate, data_bitrate, at_ms, source
        FROM occupancy
        WHERE channel = ? AND at_ms > ? AND at_ms <= ?
        """,
        (channel, left, right),
    ).fetchall()
    return [{key: row[key] for key in row.keys()} for row in rows]


def _exclusive_rows(conn, channel: str, window_ms: int) -> list[dict]:
    """独占负载栏：一个标识一行，独占电控唯一，占用只算正式册页。"""
    right = _window_edge(conn, channel)
    left = right - window_ms
    attribution = {
        (row["arbitration_id"], row["extended"]): row
        for row in attribution_rows(conn, channel)
    }
    folio_rows = conn.execute(
        """
        SELECT arbitration_id, extended, ecu_name, nom_bits, dat_bits, nominal_bitrate, data_bitrate
        FROM log_folio
        WHERE channel = ? AND received_ms > ? AND received_ms <= ?
        """,
        (channel, left, right),
    ).fetchall()
    busy: dict[tuple, float] = {}
    for row in folio_rows:
        key = (int(row["arbitration_id"]), bool(row["extended"]))
        busy[key] = busy.get(key, 0.0) + occupancy_us(
            int(row["nom_bits"]), int(row["dat_bits"]),
            int(row["nominal_bitrate"]), int(row["data_bitrate"]),
        )
    scrap_rows = conn.execute(
        """
        SELECT arbitration_id, extended, reasons FROM scrap_bin
        WHERE channel = ? AND received_ms > ? AND received_ms <= ?
        """,
        (channel, left, right),
    ).fetchall()
    rejected: dict[tuple, int] = {}
    for row in scrap_rows:
        try:
            reasons = json.loads(row["reasons"]) if row["reasons"] else []
        except json.JSONDecodeError:
            reasons = []
        codes = {item.get("code") for item in reasons if isinstance(item, dict)}
        if not any(code in codes for code in CONTENTION_REASONS):
            continue
        key = (int(row["arbitration_id"]), bool(row["extended"]))
        rejected[key] = rejected.get(key, 0) + 1
    rows = []
    for key, item in sorted(attribution.items(), key=lambda pair: (pair[0][1], pair[0][0])):
        occupied = busy.get(key, 0.0)
        rows.append(
            {
                "arbitration_id": item["arbitration_id"],
                "arbitration_hex": item["arbitration_hex"],
                "extended": item["extended"],
                "holder": item["holder"],
                "owner": item["owner"],
                "exclusive": item["exclusive"],
                "state": item["state"],
                "occupied_us": round(occupied, 3),
                "share_pct": round(occupied / (window_ms * 1000.0) * 100.0, 2) if window_ms > 0 else 0.0,
                "rejected": rejected.get(key, 0),
            }
        )
    return rows


def load_board(conn, window_ms: int | None = None) -> dict:
    span = window_ms if window_ms and window_ms > 0 else load_window_ms()
    channels = []
    for channel in list_channels(conn):
        rows = _window_rows(conn, channel["name"], span)
        item = board_row(channel, rows, span)
        timing = inspect_channel(channel, int(channel["nominal_bitrate"]), int(channel["data_bitrate"]))
        item["sample_nominal"] = timing["nominal"]["sample_point"]
        item["sample_data"] = timing["data"]["sample_point"]
        item["frame_count"] = len(rows)
        item["exclusive"] = _exclusive_rows(conn, channel["name"], span)
        channels.append(item)
    hot = max(channels, key=lambda item: item["load_pct"]) if channels else None
    cut = watch(
        {
            "load_pct": hot["load_pct"] if hot else None,
            "threshold_pct": hot["threshold_pct"] if hot else None,
            "tone": hot["tone"] if hot else None,
        }
    )
    return {
        "ok": True,
        "window_ms": span,
        "channels": channels,
        "armed_cuts": cut["armed_cuts"],
        "cut_mutated": cut["cut_mutated"],
        "cut_watch": cut["notes"],
    }
