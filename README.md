# 鼓罐录包

所属领域：系统与存储  
子方向：畸形字节流对抗编解码 · 车队 CAN FD 录包

把车队总线上的灵活数据率帧收进正式录包册。长度码必须和载荷字节数一致，速率切换位不能中途改口，错误被动与脱离总线的帧进废帧匣，扩展标识要先在电控登记册里。同一序号的重传只加次数，不覆盖原先的载荷和时刻。册页与册脊同一事务落库。负载板按占用时间上色，越过门槛显示越阈。

骨架：一帧要么整笔写入正式册并留下册脊，要么整笔落入废帧匣。后续若要改写入方式，只能在整笔册脊同事务与影子册页升正之间择一，不能混用。

## drumcan-07 口径（单选，不改口）

双电控争用同一仲裁标识，定为**甲路径**：整笔册脊同事务，首写者独占。

- 判定与落笔在同一把写锁里走完，同一标识同一序号的并发帧只有一帧能进正式录包册；库里另有 `(channel, sequence)` 唯一索引兜底。
- 登记过的标识必须自报电控名且与登记册一致：别台来抢收 `dual_ecu` 拒写，匿名来投收 `ecu_anonymous` 拒写，都进废帧匣留痕，回执里原因可读。
- 同载荷并发重传只加次数，不再撞唯一键报 500。
- 三面同查不假绿：电控归属面（`/api/registry/attribution`）、正式录包册、独占负载栏（`/api/loadboard` 的 `exclusive` 行），同一标识在任何时刻至多一台电控独占在线。

压测：`python scripts/stress_dual_ecu.py` —— 台架样本 DC-ECU-07，80 波 × 30 路并发抢写，要求零双影、误配零落册、尾延迟 p99 ≤ 500ms。

## 一键起

```bash
docker compose up -d --build
```

浏览器打开 http://127.0.0.1:15317 ，工号 `can01`，口令 `can01`。

库文件由环境变量 `DRUMCAN_DB` 指定，默认 `data/drumcan.sqlite`。容器里挂在 `/data/drumcan.sqlite`。

## 本机调试

```bash
pip install -r requirements.txt
set PYTHONPATH=backend
set DRUMCAN_DB=data/drumcan.sqlite
uvicorn drumcan.main:app --host 0.0.0.0 --port 15311
pytest
python scripts/count_loc.py
```

## 页面

登录、CAN 帧投喂、帧解码预览、正式录包册、废帧匣、总线负载板（含独占负载栏与电控归属面）。

## 技术栈

FastAPI、Vue 3、SQLite。单服务容器，端口 15311。
