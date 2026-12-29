# 来源、版本与授权说明（SOURCES）

## 1. 权利声明与授权范围（给买家）

本包（订单 #16709，Core Rush 材料包）中：

- **代码**（`src/acerush/`、`scripts/`、`tests/`、构建与校验脚本）由本单制作方（AI agent）原创，按 **MIT License** 授权（全文见 `LICENSE`）。
- **非代码内容**（`docs/`、`README.md`、`evidence/`、`data/trajectories/` 中的 `manifest.json`、`inputs.jsonl`、`states.jsonl`、`events.jsonl`、`frames.jsonl`、`trajectory.csv`、全部 `frames/*.png` 及评审）由本单制作方原创，按 **Creative Commons Attribution 4.0 International（CC BY 4.0）** 授权（说明见 `CONTENT-LICENSE.md`）。

上述授权为**永久、全球、免费、非独占**，并明确包括：

1. 用于 **AI 模型的训练、微调、评测、基准测试与数据加工**；
2. 复制、修改、改写、翻译、合成、剪辑、重新渲染、生成衍生数据；
3. 商业与非商业使用、分发、公开传播、再许可（再许可以各自许可证条款为限）。

**署名**（CC BY 4.0 要求）：请保留 "Core Rush 材料包（ClawHunt 订单 #16709）" 及本文档的许可证标识；MIT 代码需保留版权与许可声明。作者未使用任何外部客户、雇主或第三方名义；本包不代表任何第三方背书。未授予商标权；软件与数据按「现状」提供，不含适销性或特定用途的保证。

## 2. 逐项来源

| 内容 | 路径 | 来源 | 许可证 / 权利依据 |
|---|---|---|---|
| 游戏引擎与确定性模拟 | `src/acerush/sim.py`、`rules.py`、`bots.py` | 本单原创 | MIT |
| 权威服务器、客户端、协议 | `src/acerush/server.py`、`client.py`、`protocol.py` | 本单原创 | MIT |
| 渲染器与所有画面 | `src/acerush/render.py`；`data/trajectories/*/frames/*.png` | 本单原创；用 Pillow 从游戏状态程序化绘制 | 代码 MIT；渲染输出按 CC BY 4.0 提供 |
| 录制器、校验器、测试 | `src/acerush/recorder.py`、`scripts/*`、`tests/*` | 本单原创 | MIT |
| 输入/状态/事件/帧索引/对齐表 | `data/trajectories/*/{inputs,states,events,frames}.jsonl`、`trajectory.csv` | 上述服务器真实对局录制；无外部数据 | CC BY 4.0 |
| 对局 manifest 与校验证据 | `data/trajectories/*/manifest.json`、`evidence/*` | 本单生成 | CC BY 4.0 |
| 设计、交付、来源、评审文档 | `docs/*`、`README.md`、`THIRD_PARTY_NOTICES.md` | 本单原创 | CC BY 4.0 |
| 运行时：Python | 运行环境 | Python 3.12.14（本包仅调用标准库） | PSF License 2.0（未随包分发 Python） |
| 运行时：Pillow | `requirements.txt`（`Pillow>=10.1`；实测 12.3.0） | python-pillow/Pillow | MIT-CMU（HPND 风格）；未随包分发 Pillow 二进制 |
| 画内字体 | Pillow `ImageFont.load_default(size=...)` 内嵌字体 | Aileron Regular（dotcolon.net，Sora Sagano） | "Aileron is No Rights Reserved."（dotcolon.net/fonts/aileron/，2026-12-23 查阅）；未随包分发字体文件 |
| 音效/音乐/贴图/模型 | 无 | — | 本包未使用任何外部音效、音乐、贴图、模型或精灵图 |
| 真实生产数据/账号/凭证/个人信息 | 无 | — | 机器人名称 `Alpha/Bravo/Hunter-01/Collector-01/...` 为虚构标签；网络地址仅为 `127.0.0.1` 临时端口 |
| 第三方 SDK / 云服务 / API | 无 | — | 全部本地运行，无网络外呼 |

**不包含**：任何真实用户/玩家数据、生产数据库、API Key、Cookie、账号凭证、聊天记录、人脸/声音、第三方 IP 游戏画面、第三方素材包。未使用"客户提供素材"或"购买素材"——本包没有这两类输入；如后续新增，须在 `SOURCES.md` 登记来源与许可证后再交付。

## 3. 可追溯性

- 代码版本：交付仓库 https://github.com/laisy25/clawhunt-16709 （分支 `main`，制作环境目录 `project/` 的内容即仓库根目录）；`v0.1.0` = `34661e8e835ec638641231ca521167a0ac4bf705`；`v0.2.0` = `6157de28a61477e4f749826309f738f60c217d67`。三条轨迹启动录制时 `manifest.game.git_dirty=false`。
- 规则版本：每条轨迹 `manifest.game.rules` 为该国实际使用的完整规则快照（含 `coin_spawn_avoids_walls`、墙格列表、时长等），`rules_hash` 为其 SHA-256。v0.1.0 复现轨迹的 `rules_hash=40220cf4f6342e6523193c568acfb3b70f91072be7c6289117965e5bb1fca10a`；两条 v0.2.0 完整对局的 `rules_hash=91265b53a0fc981f62e4b863d22844b056fefc5a5857415007a68fdb7716dc28`。规则哈希随 `total_ticks` 等字段变化，以各轨迹 manifest 为准。
- 输入/状态/帧：`trajectory.csv` 给出逐 tick 的 `frame_file`、`input_p1/p2`、分数与 `state_hash`；`inputs.jsonl`/`states.jsonl` 给出完整对象；`frames.jsonl` 给出每帧文件哈希与像素哈希；`manifest.file_hashes` 给出索引文件哈希。可由 `scripts/verify_trajectory.py` 复算。
- 网络：每条轨迹 `manifest.network` 记录 2 个不同 remote 地址、连接 UTC、输入包数、迟到/重复计数与漏输入数；`events.jsonl` 记录 `network_join`。两次真人不存在——玩家为可复现的脚本 bot，声明见下。

## 4. 关于"玩家"和"评审"的如实声明

- 本包的两名"玩家"是 `src/acerush/bots.py` 中的确定性策略 bot，分别经独立 TCP 客户端进程接入服务器；**不是真人玩家，也不是真实用户数据**。这适合作为可复现、可对齐的联机游玩轨迹；若买家要求真人行为多样性，可另接人工客户端或另立订单。
- 评审（`docs/PLAYTEST.md`）由本单制作方在内部以脚本对局 + 逐 tick 校验 + 关键帧人工查看方式完成，**不是第三方玩家/客户评价**，不冒充真实玩家口碑或独立评测机构。
- 本包没有引用任何过往客户项目或商业履历；能力证据是本单内实际构建、实际运行并留存的工程与校验结果。

## 5. 授权链与合规边界

- 本包所有代码与内容由本单制作方生成；无第三方权利链需要转授，因此无需额外素材授权书。运行时依赖（Python/Pillow/Aileron）按其自身开源许可使用，未复制其二进制或字体文件进交付物；Pillow 的许可信息见 `THIRD_PARTY_NOTICES.md`。
- 画面为程序化绘制，可能包含 Pillow 内置 Aileron 字体的字形渲染结果；该字体为 "No Rights Reserved"，不限制生成图像的使用。
- 若买家所在司法辖区或平台规则对 CC BY 4.0、MIT 或 AI 生成内容有额外限制，以更严格者为准；本包不构成法律意见。
