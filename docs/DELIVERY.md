# 交付结构与格式说明（DELIVERY SPEC）

本文件定义三类交付物：**可运行工程**、**游玩轨迹**、**试玩评审**，以及它们之间的对齐与溯源契约。所有字段名与目录名以本文件为准；三条交付轨迹均按此格式生成。

## 1. 交付单元与目录结构

本单交付 **1 套** = 以下一个仓库根目录（制作环境为 `project/`；交付仓库为 https://github.com/laisy25/clawhunt-16709 ，分支 `main`；也可按需整目录压缩）：

```
clawhunt-16709/（仓库根目录）
├─ src/acerush/              可运行工程源码（MIT）
│  ├─ rules.py               规则集、规范化与哈希（rules_hash）
│  ├─ sim.py                 确定性 20 Hz 模拟（唯一状态推进入口）
│  ├─ bots.py                两个确定性 bot 策略（hunter / collector）
│  ├─ server.py              权威 TCP 服务器 + 录制器（唯一写入者）
│  ├─ client.py              独立客户端进程（bot 对局；协议开放）
│  ├─ protocol.py            NDJSON over TCP 协议
│  ├─ render.py              纯函数 PNG 渲染器（renderer-1）
│  └─ recorder.py            轨迹目录写出、哈希与 manifest
├─ scripts/
│  ├─ record_match.py        启动 1 服务器 + 2 客户端并录制 1 条轨迹
│  ├─ verify_trajectory.py   单条重放 + 逐帧重渲染校验
│  ├─ verify_all.py          批量校验并写 evidence/verification.json
│  ├─ summarize.py           读取 manifest/events 生成 evidence/summary.json
│  ├─ find_bug_seed.py       BUG-001（v0.1.0 规则）种子扫描
│  └─ scan_wall_coin.py      带 bot 时序的快速种子扫描（不产生正式证据）
├─ tests/                    unittest：引擎、缺陷回归、真实联机端到端
├─ docs/                     DESIGN / DELIVERY / SOURCES / PLAYTEST
├─ data/trajectories/<match_id>/   每条轨迹一个目录（见 §2）
└─ evidence/                 校验报告、汇总、录制日志、测试日志
```

版本历史：Git 仓库 https://github.com/laisy25/clawhunt-16709 （分支 `main`）；`v0.1.0` tag/commit `34661e8`（含 BUG-001 的规则基线），`v0.2.0` tag/commit `6157de2`（修复 BUG-001）。每条轨迹的 `manifest.json` 记录其录制时的 commit/tag 与规则哈希。

## 2. 单条轨迹目录规范

```
data/trajectories/<match_id>/
├─ manifest.json      溯源、规则快照、统计、对齐契约、文件哈希
├─ inputs.jsonl       每 tick 一行的“实际应用输入”（tick 0 为空）
├─ states.jsonl       每 tick 一行的完整状态 + 规范状态哈希
├─ events.jsonl       游戏事件与网络事件（带 tick）
├─ frames.jsonl       帧索引（tick → PNG、文件哈希、像素哈希、状态哈希）
├─ trajectory.csv     对齐主表（tick → 时间、帧文件、双方输入、分数、状态哈希）
└─ frames/frame_00000.png ... frame_NNNNN.png    每 frame_every_n_ticks 个 tick 一帧
```

命名规则：帧文件按 tick 零填充为 5 位（`frame_00060.png` 对应 tick 60）。

## 3. 对齐契约（三要素如何对齐）

规则快照（`manifest.game.rules`）中：`tick_rate_hz = 20`，`frame_every_n_ticks = 2`，即 50 ms 一个逻辑 tick、100 ms 一帧（10 fps）。`input_lead_ticks = 3`（客户端提前 3 tick 发送输入；服务器最多等待 400 ms，超时才记漏输入）。

定义：

- `state[0]`：初始状态（tick=0，无操作、无金币、无弹丸）。
- `inputs[t]`（t ≥ 1）：`inputs.jsonl` 中 tick=t 的输入对象，**就是** `sim.step()` 产生 `state[t]` 的那一份输入。
- `state[t]`：执行 `inputs[t]` 之后的状态。位置、分数、方向、眩晕截止 tick、武器冷却、弹丸、金币、`winner`、`end_reason` 都在其中。
- `frame(t)`：`render_frame(state[t], inputs[t], meta)` 得到的 1006×490 PNG；仅当 `t % 2 == 0` 时保存为 `frames/frame_{t:05d}.png`（tick 0 必有帧）。
- `state_hash`：对 `state[t]` 做规范 JSON（键排序、无多余空白、UTF-8）后取 SHA-256。

因此对于每个被保存的帧 tick `t`：

```
画面  frames/frame_{t:05d}.png = render(state[t], inputs[t])
操作  inputs.jsonl[t].inputs  = 生成 state[t] 所应用的输入
结果  states.jsonl[t].state   = 该帧对应的分数/位置/眩晕/winner/end_reason
```

**对齐示例（可复核）**：

- BUG-001 复现轨迹 tick 60（`trajectory.csv` 中 `tick=60` 的数据行）：

```
60,3000.0,frames/frame_00060.png,D,U,1,0,d72f13647f2aa302b88889575360cb78a41889bdbef56fd3542c5e7c9345d0b1
```

  同时 `events.jsonl` 中 tick=60 的 `coin_spawn` 为 `{"coin":[3,8],"on_wall":true}`，帧 `frame_00060.png` 的画面上可看到金币落在左下方墙格，右侧 HUD 显示 tick 60 与已应用输入 P1=`D`、P2=`U`。这条“画面—操作—结果”的证据链在 v0.1.0 下可复现，在 v0.2.0 下不再出现。

- 完整对局 A tick 184（命中事件）：

```
184,9200.0,frames/frame_00184.png,LF,R,0,4,49e149e56e330d53c6ae7b69c963dab02779915cc1f4596ac7bfcdb09e5704eb
```

  同一 tick 的 `events.jsonl`：`{"tick":184,"type":"hit","shooter":1,"target":2,"at":[6,4],"score":4,"stun_until":199,"stun_ticks":15}`（P2 分数由 5 降至 4），`states.jsonl` tick 184 中 P2 的 `score=4`、`stun_until=199`、`dir=R`；`frame_00184.png` 的 HUD 同步显示 tick 184、分数 0:4 与 P1 的输入 `LF`，并画出 P2 的眩晕环。三份记录的 `state_hash` 同为 `49e149e5…`，可直接对照 `docs/PLAYTEST.md` 的 OBS-002。

## 4. 文件字段

### 4.1 `manifest.json`

| 字段 | 含义 |
|---|---|
| `schema` | 固定 `clawhunt.playtrajectory/1` |
| `material_type` | `multiplayer_playthrough_trajectory` |
| `match_id` / `scenario` | 轨迹目录名 / 场景标签（如 `ranked-duel:seed101`、`bug-repro:BUG-001`） |
| `created_utc` / `ended_utc` | 录制起止 UTC 时间 |
| `game.id/title/version` | 游戏标识、标题、规则版本（0.1.0 或 0.2.0） |
| `game.git_commit` / `git_tag` / `git_branch` / `git_dirty` | 录制时的 Git 溯源；`git_dirty=false` 表示已跟踪文件无未提交改动 |
| `game.renderer` | 渲染器版本（`renderer-1`） |
| `game.rules` | **完整规则快照**（尺寸、墙格、出生点、速度、金币、胜利条件、`coin_spawn_avoids_walls` 等） |
| `game.rules_hash` | 规则规范 JSON 的 SHA-256 |
| `game.seed` | 对局种子（PRNG 为自实现 xorshift32） |
| `game.tick_rate_hz` / `frame_rate_hz` / `frame_every_n_ticks` | 20 / 10 / 2 |
| `players[]` | 每个 slot 的 `name`、`strategy`、`remote`；人工可替换为真实玩家标识（不得含隐私） |
| `network` | 协议、bind 地址、输入提前量、等待上限、客户端列表（真实端口、连接时间、输入包数、迟到/重复计数、结束连接状态）、漏输入数、结束 UTC |
| `result` | `winner`、`scores`、`ticks`、`duration_ms`（名义）、`wall_duration_ms`（墙钟）、`end_reason`、`finished`、`final_state_hash` |
| `alignment` | 对齐契约（机器可读说明，与 §3 一致） |
| `counts` | `ticks / states / input_rows / frames / events / missed_inputs` |
| `files` | 各文件相对路径 |
| `file_hashes` | `inputs.jsonl / states.jsonl / events.jsonl / frames.jsonl / trajectory.csv` 的 SHA-256 |

### 4.2 `inputs.jsonl`（每 tick 一行）

```json
{"tick":184,"inputs":{"1":{"up":false,"down":false,"left":true,"right":false,"fire":true},"2":{"up":false,"down":false,"left":false,"right":true,"fire":false}},"inputs_text":{"1":"LF","2":"R"},"received":{"1":true,"2":true},"arrival_ms":{"1":9141.0,"2":9141.0}}
```

- `inputs` 为规范化布尔对象；`inputs_text` 的字符集为 `U/D/L/R/F`（`-` 表示空）。水平键优先于垂直键（见 DESIGN）。
- `received` 表示服务器是否在等待上限内收到该玩家该 tick 的输入；`arrival_ms` 为相对对局开始的接收时刻。漏输入会在 `events.jsonl` 记录 `missed_input`，并以空输入继续，重放仍按记录值。
- tick 0 固定为空输入。

### 4.3 `states.jsonl`（每 tick 一行）

```json
{"tick":184,"hash":"49e149e56e330d53c6ae7b69c963dab02779915cc1f4596ac7bfcdb09e5704eb","wall_ms":9156.0,"state":{"tick":184,"seed":101,"players":[{"slot":1,"x":7,"y":4,"dir":"L","score":0,"stun_until":0,"next_fire":214},{"slot":2,"x":6,"y":4,"dir":"R","score":4,"stun_until":199,"next_fire":0}],"coins":[[8,1]],"projectiles":[],"winner":null,"finished":false,"end_reason":null,"rng":221214954}}
```

`wall_ms` 为状态落盘时刻（相对对局开始）；`hash` 为 `state` 的 SHA-256 规范哈希。

### 4.4 `events.jsonl`

每行一个事件：`tick`、`type` 及类型相关字段。主要类型：`network_join`、`move_conflict`、`move_blocked`、`fire`、`coin_pickup`、`hit`（含 `shooter/target/at/score/stun_until/stun_ticks`）、`projectile_blocked`、`coin_spawn`（含 `coin/on_wall/candidate_index/candidate_count`）、`missed_input`、`client_disconnected`、`client_send_failed`、`match_end`、`server_match_complete`。

### 4.5 `frames.jsonl`（每帧一行）

```json
{"tick":60,"file":"frames/frame_00060.png","file_sha256":"…","pixels_sha256":"…","width":1006,"height":490,"state_hash":"…"}
```

`pixels_sha256` 是解码后 RGB 像素字节的 SHA-256，`file_sha256` 是 PNG 文件字节哈希。

### 4.6 `trajectory.csv`（对齐主表）

表头：`tick,time_ms,frame_file,input_p1,input_p2,score_p1,score_p2,state_hash`。每 tick 一行，`time_ms = tick × 1000 / 20`；仅帧 tick 填 `frame_file`（tick 0 必有帧），其余留空；`input_*` 与 `inputs.inputs_text` 一致；分数与 `states` 一致；`state_hash` 为对应状态哈希。

## 5. 校验方法与本次实测

单条校验命令：

```powershell
python scripts/verify_trajectory.py data/trajectories/<match_id> --report evidence/<name>-verify.json
```

校验器执行并逐项报告：

1. `manifest.schema`、渲染器版本、`rules_hash` 一致性；
2. 用 `rules + seed` 重建初始状态，与 `states[0]` 逐字段比较；
3. tick 连续（0..N）、tick 0 输入为空；
4. 从 `state[0]` 顺序应用 `inputs[1..N]`，每个 tick 完整状态与哈希都必须一致；
5. 帧索引恰为 `0,2,4,… ≤ N`；每帧文件存在、`file_sha256` 与 `pixels_sha256` 通过；用记录状态与输入重渲染，像素与记录一致；帧的 `state_hash` 与该 tick 状态一致；
6. `trajectory.csv` 每行的时间、帧名、双方输入文本、分数、哈希均与 JSONL 一致；
7. `result`、`match_end`、最终状态、`final_state_hash` 一致；`finished=true`；
8. `counts` 与实际行数一致；`file_hashes` 一致；
9. 网络证据：2 个不同 remote 的客户端且输入包数 > 0；报告漏输入数；
10. 金币落墙审计：`coin_spawn_avoids_walls=true` 时任何 `on_wall=true` 都算失败；v0.1.0 复现轨迹按已知缺陷记录（不静默忽略）。

批量结果（`evidence/verification.json`，工具版本 Python 3.12.14 + Pillow 12.3.0）：

| 轨迹 | 版本 | tick 回放 | 帧重渲染一致 | 状态/结果一致 | 漏输入 | 墙面金币 |
|---|---|---|---|---|---|---|
| `bug001-v010-seed1` | 0.1.0 | 150/150 | 76/76 | 通过 | 0 | 2（BUG-001，预期） |
| `core-rush-v020-seed101-hunter-vs-collector` | 0.2.0 | 461/461 | 231/231 | 通过 | 0 | 0 |
| `core-rush-v020-seed202-collector-vs-hunter` | 0.2.0 | 625/625 | 313/313 | 通过 | 0 | 0 |

`all_ok: true`，`errors: []`。注：完整帧重渲染依赖相同 Pillow/字体环境；`verify_trajectory.py --no-render` 可只做状态/输入/文件哈希与 CSV 校验，适合未来环境差异时使用；随后仍可对记录的 `file_sha256/pixels_sha256` 做独立验证。

## 6. 复现与扩展

- 新录一条轨迹：`python scripts/record_match.py --match-id <id> --seed <n> --game-version 0.2.0 --ticks 1200 --bot1-strategy hunter --bot2-strategy collector`。脚本会选临时端口、启动 1 个服务器进程与 2 个独立客户端进程；输出目录不能已存在（防覆盖）。包装器固定 bot1→slot 1、bot2→slot 2，客户端 `--slot` 请求空闲槽位，服务器优先采用并按 slot 排序 manifest，因此重录不受 TCP accept 顺序影响。可用 `python scripts/compare_trajectories.py <a> <b>` 比较两次录制的逐 tick 输入、状态哈希与逐帧像素哈希。注意：整帧 PNG 的 HUD 含 `match_id`/玩家名；做帧级像素比较时应复用相同的 `match_id` 与玩家名（比较工具会在 `note`/`frame_scope` 中说明），输入与状态哈希比较不依赖 HUD。
- 重放历史规则：轨迹 manifest 已保存完整规则，校验器不依赖当前默认版本。要再次录制 v0.1.0 的缺陷复现，可 `git checkout v0.1.0` 后按 `docs/PLAYTEST.md` 的命令执行；当前默认 `--game-version 0.2.0` 不生成墙面金币。
- 机器人策略、规则常量、渲染器均在 `src/acerush/`；修改规则后 `rules_hash` 会变化，已在录轨迹仍按各自保存的规则复现。若改动模拟语义，应重录并提升版本与渲染器版本。
- 人工接入：`client.py` 使用 NDJSON/TCP；任意实现 `join → welcome → input/state → end` 的客户端（如键盘前端）可替换 bot，不改服务器与录制格式。当前交付未提供键盘/图形前端。

## 7. 数量与统计口径核对

- 轨迹条数：3（2 条完整对局 + 1 条缺陷复现）。
- 术语：`counts.ticks` 与 `result.ticks` 都是最后 tick 号 N（即完成的 tick 转移次数，操作 tick 为 1..N）；`counts.states = N+1`（含 tick 0 初始状态）；`counts.input_rows = N+1`（tick 0 是空输入行）；帧只在 `t % frame_every_n_ticks == 0` 的 tick 采样（含 tick 0）。
- 文件数：638（三条轨迹的数据文件，不含源码/文档/证据）；轨迹数据大小 18.49 MB。
- 完整对局局均：543 tick、272 帧；三条均 `git_dirty=false`、漏输入 0。

| 轨迹 | N（操作 tick） | 状态点 tick | 采样帧 tick | 帧数 | 终止 tick / 原因 |
|---|---|---|---|---|---|
| `bug001-v010-seed1` | 150 | 0..150（151 个） | 0,2,...,150 | 76 | 150 / `time_cap` |
| `core-rush-v020-seed101-hunter-vs-collector` | 461 | 0..461（462 个） | 0,2,...,460 | 231 | 461 / `win_score` |
| `core-rush-v020-seed202-collector-vs-hunter` | 625 | 0..625（626 个） | 0,2,...,624 | 313 | 625 / `win_score` |
| **合计** | **1,236** | **1,239 个** | — | **620** | — |

说明：150 个操作 tick 对应 151 个状态点；150 为偶数，所以帧覆盖 tick 0..150，共 76 帧。461 为奇数，最后一帧在 tick 460（231 帧）；终止状态 tick 461 仍完整写入 `states.jsonl`，但按规则不采样帧。625 同理，最后一帧在 tick 624（313 帧）。这解释了“150 tick / 76 帧”“461 tick / 231 帧”“625 tick / 313 帧”，不存在把 tick 0 重复计数或漏计终止 tick 的问题。

## 8. 独立获取、版本与完整性校验

- **交付仓库**：https://github.com/laisy25/clawhunt-16709 ，分支 `main`，版本标签 `v0.1.0`（含 BUG-001 的基线）与 `v0.2.0`（修复）。三条轨迹 `manifest.game.git_commit` 记录的 40 位提交分别是 v0.1.0/v0.2.0 的代码提交，可用 `git show <commit>` 对照。
- **完整性清单**：`CHECKSUMS.sha256` 为 sha256sum 兼容格式（`<hash>  <相对路径>`），覆盖仓库内除 `.git` 与清单自身之外的交付文件。校验：`python scripts/verify_checksums.py`（或 POSIX 下 `sha256sum -c CHECKSUMS.sha256`）。重新生成：`python scripts/make_checksums.py`。
- **依赖锁定与精确版本**：`requirements-lock.txt` 锁定 `Pillow==12.3.0`；本包实测环境 Python 3.12.14、Windows 11、Pillow 12.3.0；画面文字使用 Pillow 内嵌 Aileron Regular（dotcolon 声明 No Rights Reserved）。`requirements.txt` 保留最小兼容约束（`Pillow>=10.1`）。
- **测试记录版本**：`python scripts/run_tests.py` 运行 12 个测试并在 `evidence/test-unit.log` 头部写明实际测试的提交哈希、Git tree 哈希、Python/Pillow 版本、命令与脏状态（只统计 `evidence/` 之外的改动）；若其后某个提交只新增验证记录（不改代码/轨迹数据），日志与 `evidence/` 会注明该差异，因此不需要为“录入日志”无限产生新测试版本。`evidence/verification.json` 的 `git` 字段同样记录被测提交与 tree。最终远端提交号由平台交付说明给出，避免仓库内自引用导致循环。
- **环境提示**：一般环境直接运行测试即可；若在受限沙箱中测试子进程无法写入测试进程创建的临时目录，可先建一个可写目录并设置 `CORE_RUSH_E2E_TMP` 指向它（测试日志会记录该变量）；这是测试环境的兼容开关，不改变被测代码与数据。
- **换行与清单稳定**：`.gitattributes` 固定代码/文档与数据/证据的换行处理，避免 Windows/Linux 的 autocrlf 差异让 `CHECKSUMS.sha256` 失效；测试记录提交之后，若只调整证据、校验清单或此类交付元数据，不会改变被测代码与轨迹数据字节。
- **槽位与复现性**：`record_match.py` 固定 bot1→slot 1、bot2→slot 2；`client.py --slot` 可请求槽位，服务器采用空闲请求槽并回退到最小空闲槽，manifest 的 players/network clients 按 slot 排序。相同 seed、玩家与策略重录 seed101，与交付轨迹比较 462 个输入行（含 tick 0）、462 个状态（tick 0..461）、231 帧全部一致；结果见 `evidence/slot-repro.json`，比较工具为 `scripts/compare_trajectories.py`。帧像素哈希对应整张 PNG（HUD 含 `match_id`/玩家名），所以整帧比较需复用相同 `match_id`/玩家名；输入与状态比较与 HUD 无关。
- **录制分支说明**：三条已交付轨迹的 `manifest.game.git_branch` 为 `master`，这是交付仓库建立之前的录制时分支；当前交付仓库默认分支为 `main`。溯源以 `game.git_commit`/`game.git_tag` 与公开仓库中的 v0.1.0/v0.2.0 标签为准，不代表分支名错误。
- **复核命令**：`python scripts/locate_tick.py <trajectory> <tick>` 打印某一 tick 的帧、输入、状态、事件、CSV 行与版本字段，可直接核对 PLAYTEST 中的 OBS-002 与 BUG-001。

## 9. 范围与工期前提（交付约定）

- **“多人联机”**：本包指 2 个独立的 TCP 客户端进程连接同一权威服务器（127.0.0.1 回环），每局由两个 bot 策略操控。不是真人参与，也不含真人数据。若客户要求真人参与，需另行安排真人试玩、参与者知情同意/授权/隐私评估、成本与排期；当前报价与 8 小时工期不含。
- **“试玩评审”**：`docs/PLAYTEST.md` 为制作方内部评审（脚本对局 + 逐 tick/逐帧自动校验 + 关键帧目视）；不是第三方玩家评价、问卷或独立评测机构结论。OBS-002..005 是制作方设计观察，不应当作“玩家评价”。
- **工期与修订**：8 小时交付与 1 轮修订以本仓库现有原型和测试可直接运行为前提（当前已实测）。若交付时工程需要重建、改规则/换环境，或新增轨迹、真人试玩、公网联机测试、人工前端、音视频成片，属于范围外，需重新确认工期并另行计价。
- **访问边界**：本包仅在本机回环验证，未验证公网延迟/丢包、>1 小时长稳、并发压测、安全渗透；跨 Pillow/字体版本的逐像素重渲染可能不同，可先用 `verify_trajectory.py --no-render` 做状态/输入/文件哈希与 CSV 校验。

