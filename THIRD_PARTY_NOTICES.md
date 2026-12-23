# 第三方运行时依赖与字体说明（THIRD_PARTY_NOTICES）

本交付物**不包含、不随包分发**以下第三方二进制、字体文件或源代码；它们仅作为运行/生成环境使用。清单用于来源可追溯。

| 组件 | 版本（实测） | 用途 | 许可证 | 获取 |
|---|---|---|---|---|
| Python | 3.12.14 | 运行时（标准库：`socket`、`threading`、`json`、`hashlib`、`csv`、`subprocess`、`argparse`、`unittest` 等） | PSF License 2.0 | https://www.python.org/ |
| Pillow (PIL) | 12.3.0 | 仅用于帧的 PNG 编码/解码与文字渲染 | MIT-CMU（HPND 风格） | https://python-pillow.org/ ; https://github.com/python-pillow/Pillow |
| Aileron Regular | Pillow 内嵌 | `ImageFont.load_default(size=...)` 的默认字体，出现在渲染画面文字中 | "Aileron is No Rights Reserved."（dotcolon.net/fonts/aileron/） | https://dotcolon.net/fonts/aileron/ |
| Git | 2.56.1（Windows build） | 仅用于版本历史/溯源；不参与运行 | GPL-2.0 | https://git-scm.com/ |

说明：

- `requirements.txt` 只要求 `Pillow>=10.1`；服务器的模拟/网络逻辑仅依赖 Python 标准库，渲染与校验需要 Pillow。
- Pillow 的 `ImageFont.load_default()` 在 10.1+ 中内嵌 Aileron Regular 字形数据；本包没有单独复制字体文件，输出仅为 PNG 像素。Aileron 页面声明 "No Rights Reserved"（可自由使用、修改、再分发，无保证）。
- 本项目未使用任何第三方游戏引擎、模型、音频、贴图、图标库、云端 API 或数据服务。
- 若未来加入第三方素材，应先在本文件与 `docs/SOURCES.md` 中登记来源、许可证与授权链，再进入交付包。
