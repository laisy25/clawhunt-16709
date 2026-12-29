# Core Rush 设计说明（DESIGN）

## 1. 作品定位

**Core Rush** 是一个原创的双人实时联机竞技游戏，用于产生多人联机游玩轨迹素材。玩家在 15×11 的网格竞技场中移动、拾取能量核心（金币）得分，也可沿直线发射弹丸：命中对手时对手扣 1 分并被眩晕 15 tick。先达到 10 分者获胜；最长 60 秒，时间到按分数判定（同分为平局）。

- 一局 2 名玩家（slot 1/2），通过 TCP 各自连接同一权威服务器；服务器是唯一状态推进者与唯一轨迹写入者。录制包装器固定 bot1→slot 1、bot2→slot 2（join 可请求空闲 slot），因此重录不受 TCP 连接顺序影响。
- 输入延迟 3 tick（150 ms）预约制：客户端根据 `state[t]` 决策并发送 tick `t+3` 的输入；服务器按 tick 等待输入（上限 400 ms），超时记空输入并写入 `missed_input` 事件。
- 两个内置 bot 策略（`hunter` 与 `collector`）用于可重复录制；协议允许替换为人工客户端（本包未附图形/键盘前端）。

## 2. 规则快照

默认规则（v0.2.0；每条轨迹的 `manifest.game.rules` 保存其实际快照）：

| 规则 | 值 |
|---|---|
| 场地 | 15 × 11 格；外圈围墙 + 对称柱：`(3,2)(3,3)(11,2)(11,3)(3,7)(3,8)(11,7)(11,8)(7,2)(7,3)(7,7)(7,8)(5,5)(9,5)` |
| 出生点 / 朝向 | P1 `(2,5)` 朝 `R`；P2 `(12,5)` 朝 `L` |
| 计时 | 20 tick/s（50 ms/tick）；`total_ticks=1200`（60 s） |
| 画面采样 | 每 2 tick 一帧（10 fps）；tick 0 必采样 |
| 胜利 | 先到 `win_score=10`；或 1200 tick 后分数高者胜，平分为 `tie`；`end_reason ∈ {win_score, time_cap}` |
| 金币 | 每 30 tick（1.5 s）尝试生成 1 枚，场上最多 3 枚；拾取 +1 分 |
| 射击 | 冷却 30 tick（1.5 s）；弹丸每 tick 前进 1 格；命中对手 −1 分（不低于 0）并眩晕 15 tick |
| 眩晕 | 命中发生在 tick `t` 时 `stun_until = t + 15`；tick `t+1 .. t+15`（含）该玩家输入全部忽略；`t+16` 恢复 |
| 输入优先级 | `left/right` 优先于 `up/down`；同方向键互斥（同时按下取左/右）；不能斜向移动 |
| 碰撞 | 不能进入墙格；双方可同时交换位置；双方目标为同一格且目标为空时，由 tick 奇偶决定优先方（偶数 tick P1、奇数 tick P2），另一人等待；优先方不能进入等待者仍占据的格子 |
| 金币候选 | 排除已有金币、双方当前位置、弹丸所在格；**v0.2.0 起同时排除墙格**（v0.1.0 不排除，即 BUG-001） |
| 计分 | `coin=+1`，`hit_penalty=-1`（`max(0, score)`） |

规则以 Python 字典保存在 `src/acerush/rules.py::default_rules()`；`normalise_rules()` 归一化（墙排序等），`rules_hash = SHA-256(canonical_json(rules))`。轨迹必须携带自己的规则快照，校验器据此重建，不依赖当前默认版本。

## 3. 单 tick 执行顺序（确定性）

`CoreRushSim.step(inputs)` 严格按下列顺序执行，输入是 tick `t` 的双方按键：

1. 读取输入；若 `t <= stun_until`，该玩家本 tick 的移动与开火都被忽略（方向不变）。
2. 计算移动意图；尝试移动即更新朝向（即使被墙/碰撞挡住）；分辨率见 §2 碰撞与优先级。
3. 开火判定：`fire` 为真且 `t >= next_fire`；在（移动后的）位置生成弹丸，`next_fire = t + 30`。
4. 拾取：玩家脚下若有金币则移除并 `+1` 分。
5. 所有弹丸（含本 tick 新生成的）前进 1 格；撞墙/出界移除；命中敌方玩家则扣分、设 `stun_until=max(stun_until, t+15)` 并移除；命中自己无效（自弹被移除，不伤自己）。
6. 金币生成（`t % 30 == 0` 且场上不足 3 枚）：候选取所有非占用格，v0.2.0 再排除墙格；用 `XorShift32(seed)` 的 `next_u32() % len(candidates)` 选下标，候选按 `(y, x)` 升序。
7. 结束判定（达到 10 分或到达 1200 tick）；写入 `winner`、`finished`、`end_reason`。
8. 规范化金币/弹丸列表，记录 `rng` 新状态，计算 `state_hash`。

`state[t]` 是执行 tick `t` **之后**的状态；`inputs[t]` 是产生它的输入。`state[0]` 为初始状态，`inputs[0]` 固定为空。状态内不包含墙钟时间、进程 ID、随机库状态等不稳定量。

### 确定性保证

- PRNG 为自实现 xorshift32（`seed` 为 0 时替换为 `0x9E3779B9`），不依赖 Python `random` 或平台时钟。
- 排序规则固定：金币按坐标排序、弹丸按生成顺序、候选格按 `(y, x)`、冲突优先级按 tick 奇偶。
- 哈希使用 `json.dumps(sort_keys=True, separators=(",",":"))` 的 UTF-8 字节做 SHA-256；浮点不进入状态。
- 网络到达顺序不影响记录：服务器只把**实际应用的**输入写入 `inputs.jsonl`；迟到/重复输入只计数，不改写已应用输入。

## 4. 网络与录制

### 4.1 协议（NDJSON over TCP）

每帧一行 JSON，UTF-8，末尾 `\n`。消息：

- 客户端 → 服务器：`{"type":"join","protocol":1,"name":"...","strategy":"hunter|collector|manual","slot":1|2}`（`slot` 可省略；服务器采用空闲的请求槽位，否则分配最小空闲槽位）；`{"type":"input","tick":T,"seq":N,"keys":{...}}`；`{"type":"bye"}`。
- 服务器 → 客户端：`{"type":"welcome","player":1,"match_id":...,"rules":{...},"initial_state":{...},"lead_ticks":3,"tick_rate_hz":20,"total_ticks":1200}`；`{"type":"state","tick":T,"state":{...}}`；`{"type":"end","match_id":...,"result":{...}}`。

服务器只接受 2 个连接，绑定 `127.0.0.1` 临时端口；每个连接由独立线程读取输入，主线程按 20 Hz 推进。`record_match.py` 启动两个客户端时分别请求 slot 1 与 slot 2，`manifest.players`/`network.clients` 按 slot 排序，因此“相同 seed、玩家、策略”的重录不会因 TCP accept 顺序互换槽位。每 tick 等待双方输入至多 400 ms；未到者为空输入并记 `missed_input`。录制器在生成 `state[t]` 的同一步写出该 tick（含 PNG 帧），再向客户端广播状态。

### 4.2 录制器

`TrajectoryRecorder` 维护一个对局目录：`inputs.jsonl`、`states.jsonl`、`events.jsonl`、`frames.jsonl`、`trajectory.csv` 与 `frames/*.png`；`manifest.json` 在所有 tick 结束后最后写入，并计算 5 个索引文件的 SHA-256。帧文件与 `frames.jsonl` 在每帧生成时写出；帧记录包含文件哈希、像素哈希、状态哈希。`manifest.counts` 用于与文件实际行数交叉核对。

录制不删除/覆盖已有目录（`mkdir(exist_ok=False)`）；同一目录无法覆盖重录，避免证据混淆。`manifest.game.git_commit/tag/dirty` 在录制开始时读取，用于把轨迹绑定到代码版本；`game.git_branch` 记录**录制时**所在分支。现有三条轨迹录制于交付仓库建立之前，故其 `git_branch` 为 `master`；交付仓库当前分支为 `main`，溯源以 `git_commit`/`git_tag`（均存在于公开仓库）为准。

### 4.3 渲染

`render_frame(state, inputs, meta)` 是纯函数：使用 Pillow 在内存中绘制 1006×490 RGB 图像（网格、墙、金币、弹丸、玩家、方向/眩晕、HUD、tick、已应用输入、分数、状态哈希前缀），无外部图片/音频/字体文件；文字使用 Pillow 自带的默认字体（Aileron Regular，见 `THIRD_PARTY_NOTICES.md`）。相同状态+输入+渲染器版本产生相同像素。`frames.jsonl` 的 `pixels_sha256` 与 `file_sha256` 分别用于独立审计像素与文件完整性。

## 5. Bot 策略

- `hunter`：BFS 追最近金币；若与对手同一行/列且直线无墙、距离 ≤ 6 格、武器就绪，则转向对手并开火（优先于金币）；能躲避 2–3 tick 内将到达自身位置的敌方弹丸（垂直于弹丸方向找安全格）。距离超过 6 格时不开火，避免全场对射。
- `collector`：只按 BFS 追最近金币并躲避弹丸，不主动开火。
- 两者在决策时使用收到 `state[t]` 对应的自身/对手位置与弹丸；输入写给 `t+3`。BFS 方向优先级固定为 `R,D,L,U`，金币目标按 `(x,y)` 排序后选 `(距离, 索引)` 最小者；无金币时去中心格 `(7,5)`。机器人不读取未来状态、不共享对手记忆，同一策略+种子产生同一决策序列。

## 6. 版本历史

| 版本 / tag | commit | 变化 |
|---|---|---|
| v0.1.0 | `34661e8` | 完整引擎/服务器/客户端/录制/校验首版；规则 `coin_spawn_avoids_walls=false`（BUG-001：金币可生成在墙格） |
| v0.2.0 | `6157de2` | 修复 BUG-001：金币候选排除墙格（`coin_spawn_avoids_walls=true`）；新增回归测试；默认规则版本改为 0.2.0 |

BUG-001 的定位、复现与修复验证见 `docs/PLAYTEST.md`；对应轨迹 `data/trajectories/bug001-v010-seed1` 使用 v0.1.0 规则快照，`core-rush-v020-*` 两条完整对局使用 v0.2.0 快照。

## 7. 运行性能（本包实测）

- 完整对局 A：461 tick，名义 23.05 s，录制墙钟 23.0 s；B：625 tick，31.25 s，墙钟 31.204 s；复现：150 tick，7.5 s，墙钟 7.468 s（含 2 个 TCP 客户端与逐帧 PNG 写出）。
- 全量校验（3 条）：1,236 tick 重放 + 620 帧重渲染，6.7–8.4 s（首次冷缓存运行 11.7 s）。
- 单条校验：76 帧 0.8–1.1 s；231 帧 2.5–3.0 s；313 帧 3.2–4.1 s。
- 输入等待上限 400 ms 在本包所有对局中未被触发（漏输入 0、迟到输入 0）；输入包数比 tick 数多约 2–3 个，是 lead=3 的预发送。

## 8. 已知边界

- 只在本机回环网络验证；未测公网延迟/丢包、NAT、多机同步与断线重连。
- 未做超过 60 秒的长局稳定性（规则上限 1200 tick）；未做并发多局压力测试。
- 未附人工键盘/图形前端；人工接入仅通过同一 TCP 协议。未实现音频、手柄、移动端。
- 帧像素的可复现性依赖相同渲染器版本与 Pillow/字体版本；跨版本用 `--no-render` 先验状态/哈希，再在同环境重渲染。
- 对局由确定性 bot 驱动；不是真人玩家行为数据。评审也由本单制作方内部完成，见 `docs/PLAYTEST.md` 的声明。
