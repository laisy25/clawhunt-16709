# B3 游玩轨迹交付包 — Core Rush（多人联机 · 中等）

**选题一句话**：两名玩家在 15×11 网格竞技场抢能量核心、可用直线射击眩晕并扣对手 1 分，先到 10 分者获胜；权威服务器以 20 Hz 推进，把每 tick 的画面、操作、结果严格对齐记录。

本包是 **一套原创、可运行、可重放、可逐帧复核** 的多人联机游玩轨迹材料：1 个可运行工程（源码、素材生成器、版本历史、设计文档）＋ 2 条完整 1v1 对局轨迹 ＋ 1 条缺陷复现轨迹 ＋ 1 份内部试玩评审 ＋ 校验证据。没有第三方版权素材、真实生产数据、凭证或个人信息。

**交付仓库**：https://github.com/laisy25/clawhunt-16709 （`main`；历史含 `v0.1.0`、`v0.2.0` 两个版本标签）。

## 交付清单（可逐项核对）

| 验收项 | 交付物 | 实测事实 |
|---|---|---|
| 1. 一套「多人联机·游玩轨迹」＋结构/格式说明 | `data/trajectories/` 三条轨迹；`docs/DELIVERY.md`、本 README | 2 条完整对局（v0.2.0）＋1 条 BUG-001 复现（v0.1.0）；共 1,236 tick、620 帧、18.49 MB、638 个文件 |
| 2. 工程能运行 | `src/acerush/`、`scripts/`、`tests/` | 12 个自动测试通过（含 1 个真实 TCP 双客户端端到端录制—校验测试）；命令见下 |
| 2. 轨迹三要素可对齐 | 每条轨迹的 `frames/`、`inputs.jsonl`、`states.jsonl`、`trajectory.csv` | 逐 tick 回放 1,236/1,236 tick 一致；620/620 帧由记录状态重渲染后像素级一致 |
| 2. 评审可定位到版本与场景 | `docs/PLAYTEST.md` | BUG-001 定位到 v0.1.0 tag/commit、match `bug001-v010-seed1`、tick 60/90、帧 `frame_00060.png`、坐标 [3,8]/[3,2]；修复在 v0.2.0 commit `6157de2` |
| 3. 可供量 | 见下文「同类可供量」 | 本单交付 1 套（3 条轨迹）；同引擎追加的机器耗时已实测并注明估算口径 |
| 4. 来源与授权 | `docs/SOURCES.md`、`LICENSE`、`CONTENT-LICENSE.md` | 代码原创、MIT；文档/帧/轨迹原创、CC BY 4.0；运行时依赖与字体来源逐项列明 |

三条轨迹：

| 轨迹目录 | 版本 | 场景 | 玩家（slot 1 / slot 2） | tick / 时长 | 帧数 | 结果 | 记录结果 |
|---|---|---|---|---|---|---|---|
| `core-rush-v020-seed101-hunter-vs-collector` | v0.2.0 | 完整对局，seed 101 | Hunter-01 / Collector-01 | 461 / 23.05 s | 231 | 4 : 10，Collector-01 胜 | `win_score` 达 10 分结束；0 次墙面金币；0 次漏输入 |
| `core-rush-v020-seed202-collector-vs-hunter` | v0.2.0 | 完整对局，seed 202 | Collector-02 / Hunter-02 | 625 / 31.25 s | 313 | 10 : 9，Collector-02 胜 | `win_score` 达 10 分结束；0 次墙面金币；0 次漏输入 |
| `bug001-v010-seed1` | v0.1.0 | BUG-001 复现，seed 1 | Alpha / Bravo | 150 / 7.50 s | 76 | 2 : 0，Alpha 胜 | `time_cap` 结束；tick 60、90 各生成 1 枚墙面金币（[3,8]、[3,2]） |

每条轨迹的 `manifest.json` 已记录：规则快照与 `rules_hash`、`seed`、`game.version`、`git_commit`、`git_tag`、`git_dirty=false`、网络客户端地址/端口/输入包数、对齐契约、文件 SHA-256、结果与结束原因。三条轨迹分别由两个**独立进程、独立 TCP 连接**的客户端在同一权威服务器上完成（127.0.0.1，临时端口；输入包 152/152、463/463、627/627，漏输入 0）。

**计数口径**：表中的 tick 指最后 tick 号 N（1..N 共 N 次状态转移）；状态点含 tick 0，共 N+1 个；帧只在偶数 tick（含 0）采样。因此 150 tick→151 个状态点、76 帧（tick 0..150），461 tick→462 个状态点、231 帧（tick 0..460），625 tick→626 个状态点、313 帧（tick 0..624）；合计 1,236 次操作 tick、1,239 个状态点、620 帧。逐局明细见 `docs/DELIVERY.md` §7。

## 工程能运行：复现命令

环境：Python 3.12（仅标准库即可运行服务器/客户端；渲染与校验需 Pillow ≥ 10.1；本包在 Python 3.12.14 + Pillow 12.3.0 + Windows 实测）。

```powershell
# 0) 获取交付仓库与带版本的代码
git clone https://github.com/laisy25/clawhunt-16709.git
cd clawhunt-16709

# 1) 安装唯一第三方依赖（Pillow；也可用 -r requirements-lock.txt 锁定 12.3.0）
python -m pip install -r requirements.txt

# 2) 全量测试：11 个引擎/端到端单元测试 + 1 个真实双客户端录制—校验测试
#    方式 A：直接运行；方式 B：python scripts/run_tests.py（写含被测提交信息的 evidence/test-unit.log）
python -m unittest discover -s tests -v

# 3) 重放并重渲染验证全部已交付轨迹（约 7–8 秒；首次冷缓存约 12 秒）
python scripts/verify_all.py

# 4) 新录一条真实联机对局（示例：300 tick，约 15 秒）
#    bot1 固定 slot 1、bot2 固定 slot 2；服务器按 join 请求分配槽位并排序 manifest
python scripts/record_match.py --match-id demo-001 --seed 303 --game-version 0.2.0 --ticks 300 `
  --bot1-name Hunter-Demo --bot1-strategy hunter --bot2-name Collector-Demo --bot2-strategy collector

# 5) 汇总已交付轨迹；比较两次录制的输入/状态/帧是否一致
python scripts/summarize.py
python scripts/compare_trajectories.py data/trajectories/<a> data/trajectories/<b>
```

实测结果（原文在 `evidence/`）：

- 测试：`Ran 12 tests ... OK`（保存于 `evidence/test-unit.log`）。
- 校验：`evidence/verification.json` → `all_ok: true`，`trajectory_count: 3`，`totals: {ticks: 1236, frames: 620, frames_rendered_and_matched: 620, replay_ticks: 1236, missed_inputs: 0, wall_coin_spawns: 2}`；2 个墙面金币只出现在 v0.1.0 的缺陷复现轨迹中。
- 录制墙钟：完整对局 A 23.0 s（标称 23.05 s）、B 31.204 s（标称 31.25 s）、缺陷复现 7.468 s（标称 7.5 s），均在名义时长 −50 ms 内。
- 校验耗时：三条合计 6.7–8.4 s（含 620 帧重渲染）：A 2.5–3.0 s、B 3.2–4.1 s、复现 0.8–1.1 s；首次冷缓存运行 11.7 s。
- 复现性：`record_match.py` 固定 bot1→slot 1、bot2→slot 2（join 可请求空闲 slot，服务器优先分配并回退），重录不再受 TCP 连接顺序影响。用相同 seed/玩家/策略重录 seed101，与交付轨迹比较 462 个输入行（含 tick 0）、462 个状态（tick 0..461）、231 帧全部一致（`evidence/slot-repro.json`；比较工具 `scripts/compare_trajectories.py`）。注意：整帧 PNG 的 HUD 含 `match_id`（与玩家名）；做整帧像素比较时需使用相同 `match_id` 与玩家名，输入/状态比较不受此限制。
- 测试记录写明被测提交与工具版本。若最终提交仅追加验证记录、未改动代码与数据，日志会注明这一差异，避免出现“录入一次日志又需要补测”的循环。

## 已实现的验收对应关系

1. **一套材料 + 结构/格式说明**：轨迹目录规范、字段表、对齐语义、示例行见 `docs/DELIVERY.md`；三条轨迹的索引与数量如上表。
2. **工程能运行**：`scripts/record_match.py` 启动权威服务器与 2 个独立客户端，记录一次完整对局；`tests/test_pipeline.py` 在临时目录中自动执行这条路径并调用校验器。源码入口：`python -m acerush.server`、`python -m acerush.client`。
3. **三要素可对齐**：对任意 tick `t`：画面 `frames/frame_{t:05d}.png = render(state[t])`；操作 `inputs.jsonl` 的 tick `t` 行就是生成 `state[t]` 所应用的输入；结果（位置、分数、眩晕、winner、end_reason）全部在 `states.jsonl` 的 `state[t]` 内。校验器从 `state[0]` 按输入重放到结束，比对全部状态哈希；再把每一帧重新渲染与记录像素哈希比对。完整定义见 `docs/DELIVERY.md`。
4. **评审可定位到版本与场景**：`docs/PLAYTEST.md` 中每条评审都带 `version / tag / commit / match_id / scenario / tick`，并给出对应文件与复核命令。BUG-001 有 v0.1.0 复现轨迹与 v0.2.0 修复后的 0 墙面金币对照。
5. **来源与授权**：`docs/SOURCES.md` 逐项列明代码、文档、画面、轨迹、运行时依赖、字体的来源与许可证；MIT（代码）与 CC BY 4.0（非代码内容）均明确覆盖 AI 模型训练与评测、复制、改写加工、分发和商业使用，署名方式已写明。

## 可独立复核入口与交付完整性

- **代码/历史/标签**：GitHub 仓库 `main` 分支，标签 `v0.1.0`（含 BUG-001 的基线）、`v0.2.0`（修复）。各轨迹 `manifest.json` 的 `git_commit` 为 40 位哈希，可用 `git log --oneline --decorate` / `git show <commit>` 核对。
- **完整性清单**：`CHECKSUMS.sha256` 列出交付文件逐文件 SHA-256（sha256sum 兼容）；`python scripts/verify_checksums.py` 一次校验。`CHECKSUMS.sha256` 与最终 Git 提交共同固定交付内容。
- **依赖锁与精确版本**：`requirements-lock.txt` 锁定测试用版本 `Pillow==12.3.0`；测试环境 Python 3.12.14、Windows 11、Pillow 12.3.0；画面字体为 Pillow 内嵌 Aileron Regular（No Rights Reserved，见 `THIRD_PARTY_NOTICES.md`）。
- **分支说明**：三条已交付轨迹的 `manifest.game.git_branch` 是录制时分支 `master`（录于交付仓库建立之前）；交付仓库当前默认分支为 `main`。溯源以 `manifest.game.git_commit`/`git_tag`（v0.1.0、v0.2.0 均存在于公开仓库）为准，不表示分支名错误。
- **测试与校验记录**：`evidence/test-unit.log`、`evidence/verification.json`、`evidence/summary.json`；独立复跑命令见上两节。最终提交号由平台交付说明给出，避免在仓库内引用自身提交号造成循环。

## 范围确认与工期前提

- **玩家**：三条轨迹中的“玩家”均为确定性 bot（`hunter` / `collector`），每个 bot 是独立 TCP 客户端进程，连接 `127.0.0.1` 上的同一权威服务器；**不是真人玩家，也不是真实用户数据**。若客户要求“多人联机”必须包含真人参与，需另行安排真人试玩，并处理参与者知情同意、隐私/授权、成本与排期；当前报价与 8 小时工期不含真人试玩。
- **评审**：`docs/PLAYTEST.md` 是制作方内部评审（脚本对局 + 逐 tick/逐帧自动校验 + 关键帧目视），**不是第三方玩家评价或用户研究**；其中 OBS-002..005 是内部设计观察，不是“玩家评价”。
- **工期前提**：8 小时交付与 1 轮修订以本仓库现有原型和测试可直接运行为前提（当前已实测通过）。若交付时工程需要重建、改规则/换环境，或追加轨迹、真人试玩、公网联机测试、人工前端、音视频成片，工期与修订边界需重新确认并另行计价。

## 同类可供量

- **本单可供量：1 套**，即上表 3 条轨迹（2 条完整 1v1 对局 + 1 条缺陷复现）及工程、评审、校验证据；规模为 1,236 tick、620 帧、18.49 MB。
- **同引擎追加（同一 Core Rush 规则集、不同 seed/角色组合）**：每条完整对局约 23–32 s 实时录制（2 个客户端并行）＋全量回放/重渲染校验约 2.5–4.2 s（实测 A/B）。按单条约 30–40 s 机器时间、另加复核与打包，**一个工作日（按 2 小时机器时段 + 复核）可追加 20–30 条经校验的同类对局**；本单交付后另约 8 条（seed 301–308）可在 1 小时内产出，是否追加由买家另行确认。该数字是依据本包实测耗时的产能估算，不是无条件承诺。
- **不在本单可供范围**：全新游戏工程/新规则集（按新单评估，中等规模预估 3–5 个工作日）；真人出镜/真人可玩键盘前端；配音、字幕、视频成片剪辑；其他语言。当前玩家为两个可复现的脚本 bot 客户端（同一协议开放，可另接人工客户端）。

## 修改边界与依赖

- 报价覆盖：本包已建成的工程源码与文档、3 条轨迹、1 份内部评审、1 轮校验证据、范围内 1 轮客观缺陷/格式不符修订（不扩大交付数量与规则范围）。
- 依赖：Python 3.10+（本包用 3.12.14）；Pillow ≥ 10.1（本包用 12.3.0，MIT-CMU）；Git 仅用于溯源，不参与运行。无网络、数据库、付费素材、云服务或 GPU 依赖。
- 排除项：新增游戏/引擎重写、真人实拍或解说、超出 3 条轨迹的新增轨迹、新增语言、商业引擎素材、第三方 IP 素材，以及验收后的新需求。新增同类轨迹可按上条单独议价。
- 已知边界：本包回放/重渲染校验在相同 Pillow 版本下执行；跨 Pillow/字体版本重渲染可能有像素差异，此时仍可先用 `--no-render` 做状态/输入/文件哈希校验，再在记录环境复验像素。未做公网高延迟/丢包、长时间稳定性（> 1 小时）与安全渗透测试，详见 `docs/PLAYTEST.md` 的「评审边界」。

## 目录

```
clawhunt-16709/（交付仓库根目录；制作环境对应 project/）
├─ README.md                    本文件
├─ LICENSE                      MIT（代码）
├─ CONTENT-LICENSE.md           CC BY 4.0（文档、画面、轨迹、评审）
├─ THIRD_PARTY_NOTICES.md       第三方运行时依赖与字体说明
├─ requirements.txt             Pillow>=10.1
├─ requirements-lock.txt        测试用锁定版本（Pillow==12.3.0）
├─ CHECKSUMS.sha256             交付文件逐文件 SHA-256 清单
├─ docs/
│  ├─ DESIGN.md                 规则、确定性、联机协议与录制设计
│  ├─ DELIVERY.md               交付结构、文件格式、对齐语义、统计口径、示例与复核步骤
│  ├─ SOURCES.md                来源、版本、授权与合规清单
│  └─ PLAYTEST.md               内部试玩评审（版本/场景/tick 定位）
├─ src/acerush/                 引擎、服务器、客户端、bot、渲染、录制
├─ scripts/                     录制、单条/批量校验、测试记录、汇总、逐 tick 定位、轨迹对比、校验清单、缺陷扫描
├─ tests/                       单元测试 + 真实联机端到端测试
├─ data/trajectories/           3 条交付轨迹（每条约 82–319 个文件）
└─ evidence/                    校验报告、汇总、录制与测试日志
```

**来源与授权摘要**：代码为本单原创并以 MIT 发布；文档、评审、渲染帧、输入/状态/轨迹数据为本单原创并以 CC BY 4.0 发布（明确允许 AI 训练与评测、改写加工、再分发与商业使用，需署名）。未使用第三方图像/音频/字体文件、真实玩家数据、生产数据、账号凭证。完整清单与逐项授权见 `docs/SOURCES.md`。
