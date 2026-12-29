# 内部试玩评审（PLAYTEST）

## 评审身份与范围声明

- **评审由本单制作方（AI agent）内部完成**：使用内置 bot 真实联机对局、逐 tick 回放/逐帧重渲染，以及对关键帧的人工目视检查。**不是第三方真人玩家评分、用户研究或独立评测机构结论**，不冒充玩家口碑。评审对象是工程可用性、轨迹可对齐性与缺陷，不构成对游戏商业可玩性的市场结论。
- 评审日期：2026-12-23（UTC+8）。环境：Python 3.12.14、Pillow 12.3.0、Windows；两台客户端进程通过 TCP 连接本机权威服务器。
- 评审覆盖版本：`v0.1.0`（commit `34661e8`）、`v0.2.0`（commit `6157de2`）；场景与版本对应关系见下表。

**证据分级（请按级别使用，避免误读）：**

| 级别 | 内容 | 性质 |
|---|---|---|
| A：自动可复核 | 三条轨迹的 `manifest/inputs/states/events/frames/trajectory.csv`、`verify_all.py` 回放与重渲染结果、事件计数、`CHECKSUMS.sha256` | 客观记录；可由任何人复跑，不依赖主观判断 |
| B：制作方内部判断 | OBS-002..005 的“评审意见” | 制作方设计观察；不是玩家评价，也不是独立评测 |
| C：本包未提供 | 真人玩家评价、问卷、用户研究、第三方评测报告 | 需要另行招募真人并处理授权/隐私/成本，本单不含 |

**本包不包含“玩家评价”。** 表内及 OBS 中的“玩家”均指确定性 bot 客户端，不是真人；如验收要求真人评价或真人参与，需另补真人试玩并取得参与者授权，当前报价与 8 小时工期不涵盖。

| 评审用轨迹 | 版本 / tag / commit | 场景 | 参与客户端（确定性 bot） | tick / 结果 | 帧数 |
|---|---|---|---|---|---|
| `bug001-v010-seed1` | 0.1.0 / `v0.1.0` / `34661e8` | `bug-repro:BUG-001` seed 1（150 tick 短局） | Alpha(hunter) / Bravo(collector) | 150；2:0，`time_cap` | 76 |
| `core-rush-v020-seed101-hunter-vs-collector` | 0.2.0 / `v0.2.0` / `6157de2` | `ranked-duel:seed101`（1200 tick 上限） | Hunter-01 / Collector-01 | 461；4:10，`win_score` | 231 |
| `core-rush-v020-seed202-collector-vs-hunter` | 0.2.0 / `v0.2.0` / `6157de2` | `ranked-duel:seed202`（1200 tick 上限） | Collector-02 / Hunter-02 | 625；10:9，`win_score` | 313 |

每条轨迹的 `manifest.json` 中 `game.version/git_commit/git_tag/git_dirty/rules_hash/scenario` 与上表一致；`git_dirty=false`。

## 缺陷记录（A 级：可复现问题，不是玩家报告）

### BUG-001（已在 v0.2.0 修复）金币生成在墙格，永远无法拾取

- **发现版本 / 场景**：v0.1.0；`bug-repro:BUG-001`，match `bug001-v010-seed1`，seed 1。
- **复现位置**：`events.jsonl` 中 tick 60 与 tick 90 的 `coin_spawn`：`[3,8]`、`[3,2]`，`on_wall=true`；`frames/frame_00060.png` 可见一枚金币落在左下柱体墙格内，`frame_00090.png` 同理（需查看 90 对应帧；60/90 均满足 `tick % 2 == 0`）。规则快照 `coin_spawn_avoids_walls=false`。
- **影响**：该局 5 次金币生成中有 2 枚落在墙格，占 40%；其中不可拾取金币长期占位，压缩可用金币数量。按设计 3 枚上限，这会提前阻塞后续生成。短局以 `time_cap` 结束（150 tick，非正常 1200 tick 上限，用于复现取证）。
- **根因**：金币候选集只排除了已有金币、玩家与弹丸所在格，没有排除墙格；`XorShift32` 下标选中墙格即生成死币。代码位置：`src/acerush/sim.py` 金币生成分支；`rules.py` 默认 `coin_spawn_avoids_walls`。
- **修复（v0.2.0，commit `6157de2`）**：候选集在 `coin_spawn_avoids_walls=true`（v0.2.0 默认）时排除全部墙格；保留字段以便按历史规则重放 v0.1.0 轨迹。新增回归测试：`test_coin_spawn_bug_v01_places_coin_on_wall`（证明 v0.1 规则可复现缺陷）与 `test_default_v02_fixes_coin_on_wall`（v0.2 默认 0 墙面金币）。
- **修复验证**：
  - v0.2.0 两条完整对局：金币生成 15 与 20 次，拾取 15 与 20 次，墙面金币 **0**（`manifest.game.rules.coin_spawn_avoids_walls=true`；`evidence/verification.json` 中 `wall_coin_spawns=0`）。
  - v0.1.0 复现轨迹仍按保存的规则快照精确重放（150/150 tick、76/76 帧），`known_defects=[BUG-001]`，不被静默当作正常数据。
  - `python scripts/verify_all.py` 报告 `all_ok=true`；`events` 中 v0.1 的 2 个 `on_wall` 是预期已知缺陷，v0.2 为 0。
- **复核步骤**：

  ```powershell
  # 直接查看已交付证据
  python scripts/verify_trajectory.py data/trajectories/bug001-v010-seed1
  # 定位 tick 60 的输入/状态/事件/帧/版本字段
  python scripts/locate_tick.py data/trajectories/bug001-v010-seed1 60
  # 复现历史规则（任意 Python；不依赖当前默认版本）
  python scripts/scan_wall_coin.py 10 150
  # 从源码重录 v0.1.0 复现（需 checkout 到 tag 后运行）
  git checkout v0.1.0
  python scripts/record_match.py --out <新目录> --match-id bug001-recheck --seed 1 `
    --game-version 0.1.0 --ticks 150 --bot1-strategy hunter --bot2-strategy collector
  ```

## 设计观察（B 级：制作方内部，不是玩家评价）

以下 OBS 是制作方对素材特性的内部观察，不是第三方玩家反馈；每条均为可定位字段，并提供可执行命令。

### OBS-002（v0.2.0）命中、扣分、眩晕与三要素同 tick 对齐可定位

- **版本 / 场景 / 定位**：v0.2.0（`6157de2`），match `core-rush-v020-seed101-hunter-vs-collector`，seed 101，**tick 184**。
- **定位命令**：`python scripts/locate_tick.py data/trajectories/core-rush-v020-seed101-hunter-vs-collector 184`（打印该 tick 的输入、状态、事件、CSV 行、帧路径与版本字段）。
- **记录**：`events.jsonl` tick 184：`{"type":"hit","shooter":1,"target":2,"at":[6,4],"score":4,"stun_until":199,"stun_ticks":15}`；同 tick 的 `inputs.jsonl` 为 P1=`LF`（左+开火）、P2=`R`；`trajectory.csv` 的 tick 184 数据行为 `184,9200.0,frames/frame_00184.png,LF,R,0,4,49e149e56e…`；`frame_00184.png` 的 HUD 同步显示 tick 184、分数 0:4、P2 眩晕环。四者互为证据。
- **评审意见**：命中后 P2 分数 5→4，`stun_until=199`，即 tick 185..199 输入被忽略；`stun_ticks` 字段为 15，与规则一致。这条记录说明“操作 LF/R → 画面/结果状态 → 事件”可按同 tick 直接审计，无需外部日志关联。

### OBS-003（v0.2.0）掩体下远程命中率偏低，射击对分数影响有限

- **证据**：A 局 14 次 `fire`、1 次命中、13 次弹丸撞墙；B 局 19 次 `fire`、1 次命中、18 次弹丸撞墙（`evidence/summary.json` 的 `event_counts`）。两局唯一命中分别发生在 tick 184 与 tick 256。
- **定位命令**：`python scripts/locate_tick.py data/trajectories/core-rush-v020-seed101-hunter-vs-collector 184`；`python scripts/locate_tick.py data/trajectories/core-rush-v020-seed202-collector-vs-hunter 256`；`python scripts/summarize.py`（重算 `event_counts.fire/hit/projectile_blocked`）。
- **评审意见**：当前“hunter 只在直线无遮挡且 ≤6 格时开火”，柱体让直线窗口很窄，因此射击更多是干扰/偶尔扣分，主要得分仍来自金币。轨迹能覆盖“移动—拾取—射击—眩晕—结算”全部机制，但若买家需要高对抗密度（更多命中/击杀）的素材，可在后续订单调整 `fire_cooldown_ticks`、命中范围或地图遮挡；本包未擅自改规则，以保持可复现性。

### OBS-004（v0.2.0）实时节奏与输入可靠性

- **记录**：三条轨迹 `missed_inputs=0`；完整对局 A 名义 23.05 s、墙钟 23.0 s（−50 ms），B 名义 31.25 s、墙钟 31.204 s（−46 ms）；复现 7.5 s 名义、7.468 s 墙钟；两客户端输入包分别 463/463 与 627/627，均按 lead=3 预发送（比 tick 数多约 2–3 个包）。`input_wait_ms=400` 未被触发。
- **定位字段**：各轨迹 `manifest.json` 的 `result.duration_ms`、`result.wall_duration_ms`、`network.missed_inputs`、`network.clients[].input_packets`；`python scripts/summarize.py` 可重算摘要，`python scripts/verify_all.py` 可重验。
- **评审意见**：在 20 Hz 下渲染每 2 tick 一帧（231/313 帧）未拖慢节奏；但这是本机回环结果，不代表公网。跨网延迟/丢包下可能出现 `missed_input`，届时轨迹仍可重放（记录的是实际应用输入），但“实时体感”未经测试。

### OBS-005（v0.2.0）策略与平衡观察

- **记录**：seed101：hunter 4 分 vs collector 10 分；seed202 角色对调后 collector 仍以 10:9 胜（`hunter` 仅命中 1 次）。结合 OBS-003，`hunter` 在射击上投入移动/转向但收益有限；`collector` 专注金币收益更稳定。两局只有一个命中，无法据此下平衡结论。
- **定位命令**：`python scripts/summarize.py`（`scores`、`hit_ticks`、`event_counts`）；`python scripts/locate_tick.py <trajectory> 184` 与 `<trajectory> 256`。
- **评审意见**：作为“素材”，两种策略能产生不同轨迹形态（4:10 与 10:9、命中时刻不同）；作为“竞技游戏”，强烈建议后续评估提高射击收益/降低金币密度或改善 hunter 的瞄准时机逻辑。该结论基于 3 条短轨迹，不构成统计显著的平衡性结论。

## 测试覆盖与运行证据

- `tests/test_sim.py`：初始状态、移动/墙阻挡、交换与同目标优先、金币拾取、开火/命中/眩晕/恢复、墙格金币缺陷与修复、400 tick 精确重放、规则哈希规范化（11 个用例）。
- `tests/test_pipeline.py`：启动 1 个服务器进程 + 2 个独立客户端进程（真实 TCP、真实临时端口），录制 40 tick，然后调用校验器验证重放、帧重渲染、CSV 关联、网络证据与槽位映射（1 个端到端用例）。
- 本次运行：12 个测试通过；实际测试的提交哈希、Git tree 哈希、Python/Pillow 版本与耗时见 `evidence/test-unit.log` 表头及末尾。若后续提交只追加验证记录，日志会注明该差异。
- 批量校验：`evidence/verification.json`，`all_ok=true`，1,236 tick 回放、620 帧重渲染全部一致，`errors=[]`；`evidence/summary.json` 给出逐轨迹事件计数与文件大小。

## 复现性补验（槽位固定）

- **发现的问题**：原录制包装器让两个客户端按 TCP 接受顺序竞争 slot 1/2。按文档重录同一 seed 时，连接顺序可能互换，得到另一条合法但对局结构不同的轨迹（例如 seed101 得到 519 tick、10:7，而不是交付的 461 tick、4:10）。这影响“相同 seed/玩家/策略可重录出同一槽位布局”的复现承诺，但不影响已交付轨迹（manifest 记录了实际 slot，且离线复算一致）。
- **修改**：`client.py` 的 join 可携带 `slot`；`server.py` 优先采用空闲请求槽位并回退到最小空闲槽，manifest 的 `players`/`network.clients` 按 slot 排序；`record_match.py` 固定 bot1→slot 1、bot2→slot 2。`tests/test_pipeline.py` 增加槽位断言。游戏规则、模拟语义、渲染器与三条已交付轨迹数据均未改动。
- **验证**：用 seed101、Hunter-01(hunter)/Collector-01(collector) 重录，与交付轨迹 `core-rush-v020-seed101-hunter-vs-collector` 比较：462 个输入行（含 tick 0 空输入）、462 个状态（tick 0..461）与 231 帧的像素哈希全部一致，终局同为 461 tick、4:10、`win_score`。比较结果保存于 `evidence/slot-repro.json`，工具为 `scripts/compare_trajectories.py`。注意：帧像素哈希包含整张 PNG 的 HUD，HUD 文本含 `match_id` 与玩家名，因此帧级像素比较需使用相同的 `match_id`/玩家名；输入行与状态哈希不受此影响。
- **分支说明**：已交付轨迹的 `manifest.game.git_branch` 是录制时分支 `master`（公开仓库建立前）；交付仓库当前为 `main`，溯源以 `game.git_commit`/`game.git_tag` 为准，不是录制错误。

## 评审边界（如实注明，未验证事项）

1. **不是真人玩家评审**：未招募真实玩家、未做主观满意度/问卷；bot 行为由固定规则生成，不能代表人类多样性。
2. **网络**：仅 127.0.0.1 回环、单机；未测公网 RTT ≥ 100 ms、丢包、NAT 穿透、断线重连、时钟漂移或多机同步。
3. **时长与并发**：单局上限 1200 tick（60 s）；未测超过 1 小时的长稳、内存增长、并发多服务器/多场次压测。
4. **前端**：未提供人工键盘/图形客户端，未做可访问性、手柄、移动端、分辨率适配测试；目前的“可玩”路径是 bot 客户端 + 广播状态。
5. **安全/合规**：仅本机回环、无外部内容；未做渗透、授权滥用、对抗性输入模糊测试；无真实数据/凭证/隐私输入，因此未做 PII 扫描（可从“无外部数据/无用户字段”直接核对）。
6. **渲染环境**：像素级重渲染在相同 Pillow 12.3.0 + 字体环境下验证；跨版本可能出现抗锯齿/字体字形的像素差异。文件哈希与像素哈希是独立的强校验；跨环境先 `--no-render`。
7. **统计**：仅 3 条轨迹（2 条完整对局），不足以做平衡性/难度/留存等统计结论；上文的策略观察是定性记录。

## 结论

- 对“B3 游玩轨迹·多人联机·中等”这一素材类别，**v0.2.0 的工程与两条完整对局可用于交付**：可运行、可重复录制、三要素可按 tick 对齐、可逐帧与逐哈希复核；BUG-001 已定位、修复并有 v0.1.0 复现与 v0.2.0 对照。
- 剩余问题主要是边界与素材特性（bot 非真人、仅回环网络、射击收益偏低），已在上文如实列出；不构成阻断性缺陷。
- 若后续要求真人玩家、公网联机、长时间稳定性或视频成片，应另行约定范围与验收。
