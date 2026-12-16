# 弦音第三方材料与依赖声明

弦音原创部分的授权见 [LICENSE](LICENSE)，架构参考见 [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md)。第三方材料由各自权利人授权，弦音的 MIT 许可不替代这些材料的原有许可。下表区分随源码提供的内容和需要另行安装的组件。

[OpenCLI](https://github.com/jackwener/OpenCLI/blob/main/LICENSE) 和 [CLI-Anything](https://github.com/HKUDS/CLI-Anything/blob/main/LICENSE) 当前主分支均采用 Apache-2.0。按 [设计记录](DESKTOP_INTERFACES.md)，本项目独立实现相关功能。若后续纳入上游代码，应按引入版本逐文件复核并履行[第 4 条](https://www.apache.org/licenses/LICENSE-2.0#redistribution)的分发义务。

## 随源码提供的声明与材料

- **Brah** · Copyright (c) 2026 KenKai。完整 MIT 声明见 [Brah-LICENSE.txt](Brah-LICENSE.txt)。[voice.py](voice.py) 调用另行安装的本地程序。源码包不含 Brah 运行环境。复制或分发 Brah 的副本或实质性部分时，须保留其版权和许可声明。
- **corner.py: Scatterplot matrices in Python** · Daniel Foreman-Mackey，JOSS 1(2), 24 (2016)，[原文](https://doi.org/10.21105/joss.00024)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。[translation_template.html](translation_template.html) 含中文翻译和重新排版，图片位置为占位符。使用原文或图像时保留作者、来源、许可链接和改动说明，不暗示作者认可。模板中的第三方原作仍按 CC BY 4.0 授权。

## 另行安装与评测

[运行依赖](requirements.txt) 由安装者另行获取。以下按组件概述本次核验的包元数据，不能替代实际分发版本的完整条款。

| 直接依赖 | 许可或核对重点 |
| --- | --- |
| PySide6、Shiboken6 | 本机包列出 LGPL-3.0-only、GPL-2.0-only 或 GPL-3.0-only 选项。逐模块确认可选许可，单独检查 Qt WebEngine 的 Chromium 组件、Qt PDF、Multimedia 及插件。 |
| Pillow、python-pptx、onnxruntime、comtypes、langgraph、langgraph-checkpoint-sqlite | Pillow 为 MIT-CMU，其他列为 MIT。保留各自原文，另核嵌入组件。 |
| numpy、pywinauto、pywin32 | NumPy 为多许可组合，pywinauto 为 BSD-3-Clause，pywin32 元数据标为 PSF。核查各二进制内附条款。 |
| rapidocr-onnxruntime、opencv-python、playwright | 包元数据为 Apache-2.0。逐项核对 OCR 权重、OpenCV 第三方组件、Playwright 浏览器及其独立许可。 |

评测依赖另见 [基础清单](evaluation/requirements.txt) 和 [对比实验清单](evaluation/requirements-bc.txt)。[BU Bench](https://github.com/browser-use/benchmark) 与 [OSWorld](https://os-world.github.io/) 为外部评测资源。引用其名称不授予分发题库、环境、截图或第三方站点内容的权利。模型服务、系统字体及外部办公软件按各自条款使用。

[openpyxl 3.1.5](https://pypi.org/project/openpyxl/3.1.5/)、其依赖 [et-xmlfile 2.0.0](https://pypi.org/project/et-xmlfile/2.0.0/) 及 [python-docx 1.2.0](https://pypi.org/project/python-docx/1.2.0/) 用于 xy_office.py 的 XLSX、DOCX 副本编辑。均为 MIT，使用未修改的外部包，未附带 wheel。分发安装包时保留各包许可及版权声明。
[XlsxWriter](https://github.com/jmcnamara/XlsxWriter) 3.3.6（BSD-2-Clause）仅用于 trial_native.py 生成测试工作簿。通过 requirements-native-test.txt 引用，未复制或修改上游源码。

## 再分发检查

1. 仅发布源码时，保留以上声明及文件内署名。运行 python check_notices.py 检查当前目录，或以源码 ZIP 路径为参数检查压缩包。检查只覆盖已登记材料。
2. 引入或改写代码、图标、字体、提示词、模型时，记录上游 URL、版本或提交、原文件、对应本地文件和改动。保留适用的版权、许可及 NOTICE。Apache-2.0 文件如经修改，须在相应文件显著说明。无法确认授权时先排除该材料。
3. 若随包分发解释器、wheel、DLL、浏览器、模型或安装器，另按实际构建生成全量清单和许可文本。采用 LGPL 路径分发 Qt 时，提供显著声明、GPL 与 LGPL 文本、对应库源码及修改或符合条款的获取方式，允许替换、重新链接、调试修改所需的逆向工程，适用时提供安装信息。核对 [Qt 许可义务](https://www.qt.io/licensing/open-source-lgpl-obligations) 和 [WebEngine 许可](https://doc.qt.io/qt-6/qtwebengine-licensing.html)。源码检查不能证明二进制包合规。
