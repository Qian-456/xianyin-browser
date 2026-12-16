# 架构参考与第三方声明

感谢以下项目和作者。弦音原创部分采用 [MIT 许可证](LICENSE)。以下按实际使用方式记录来源，便于开发者追溯实现，也便于发布时核对需要随包保留的声明。

## 架构设计参考

| 来源 | 参考了什么 | 弦音中的对应实现 |
|---|---|---|
| [OpenCLI](https://github.com/jackwener/OpenCLI) · [注册表](https://github.com/jackwener/OpenCLI/blob/main/src/registry.ts) · [发现流程](https://github.com/jackwener/OpenCLI/blob/main/src/discovery.ts) | 用元数据描述命令和访问方式，调用时再加载执行模块 | [能力目录](xy_catalog.py) 与 [命令分发](xy.py) 共用路径和参数定义。[桌面接口发现](desktop/interfaces.py) 结合本机安装情况判断能否使用。 |
| [HKUDS CLI-Anything](https://github.com/HKUDS/CLI-Anything) · [LibreOffice 后端](https://github.com/HKUDS/CLI-Anything/blob/main/libreoffice/agent-harness/cli_anything/libreoffice/utils/lo_backend.py) | 复用已安装的软件，检查超时、退出码和输出文件 | [文档转换](desktop/direct.py) 使用独立配置目录，检查导出结构后创建副本。[CLI 回读](xy_local.py) 按操作核验结果。 |

以上两项依据[桌面接口设计记录](DESKTOP_INTERFACES.md)列为设计参考，原记录保留了所读源码的版本线索。弦音的命令目录和转换入口无需安装这两个项目。仅调研过的候选方案不列为已集成组件。

其他设计对照包括 [Microsoft UFO²](https://arxiv.org/abs/2504.14603) 的应用接口与界面操作分工、[Agent Workflow Memory](https://arxiv.org/abs/2409.07429) 的工作流复用。对应讨论可对照[执行器](desktop/engine.py)和[本地操作记忆](desktop/learning.py)。这里引用研究思路，不代表复现了论文系统或实验结果。

## 随仓库保留的上游声明

- [Brah](https://github.com/KenKaiii/brah) · Copyright (c) 2026 KenKai · [MIT 许可全文](Brah-LICENSE.txt)。[语音桥接](voice.py) 和[通话面板](call_panel.py) 可连接独立安装的 Brah。仓库未附带其 Electron 运行环境。保留上游版权和许可声明。
- Daniel Foreman-Mackey（2016），[corner.py: Scatterplot matrices in Python](https://doi.org/10.21105/joss.00024)，Journal of Open Source Software 1(2), 24。[中文译稿模板](translation_template.html) 对原文做了翻译和重新排版，图像保留原样。原作按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 授权。使用译稿时保留作者、来源、许可和修改说明。

## 运行依赖与评测来源

- [PySide6 / Qt for Python](https://doc.qt.io/qtforpython-6/) 提供窗口与网页会话。[LangGraph](https://github.com/langchain-ai/langgraph) 与 SQLite 检查点用于[会话状态](agent_session.py)。[python-pptx](https://github.com/scanny/python-pptx) 用于[演示文稿编辑](desktop/presentation.py)。完整的直接依赖和版本约束见[运行清单](requirements.txt)、[评测清单](evaluation/requirements.txt)和[补充清单](evaluation/requirements-bc.txt)。
- [LibreOffice](https://www.libreoffice.org/)、[WPS](https://www.wps.cn/) 和 [Shotcut / MLT](https://shotcut.org/) 分别涉及本机应用调用或工程格式互操作。第三方应用、模型服务与账户仍遵守各自条款。
- [BU Bench](https://github.com/browser-use/benchmark) 和 [OSWorld](https://github.com/xlang-ai/OSWorld) 是评测来源。弦音的 MIT 许可不授予题库、评测素材或外部软件的再分发权。

本页记录源码仓库的来源。若发布含第三方库、模型或运行时的安装包，应按实际打包版本另行核对并附上所需的许可、版权声明、NOTICE 及其他材料。

详见[第三方材料与依赖声明](THIRD_PARTY_NOTICES.md)。发布前执行 `python check_notices.py`，另用 `python check_notices.py 源码包.zip` 核对实际交付文件。

## Chrome 页面结构

感谢 [GoogleChrome/chrome-extensions-samples 的 Native Messaging 示例](https://github.com/GoogleChrome/chrome-extensions-samples/tree/main/api-samples/nativeMessaging) 和 Chromium Authors。参考了 [Python 主机示例](https://github.com/GoogleChrome/chrome-extensions-samples/blob/main/api-samples/nativeMessaging/host/native-messaging-example-host) 的 Windows 二进制管道和长度帧协议。仓库根目录为 [Apache-2.0](https://github.com/GoogleChrome/chrome-extensions-samples/blob/main/LICENSE)，该示例文件头另注明 BSD-style。本仓库按 [Chrome 官方协议](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging) 独立实现，未打包示例源码。桌面进程通信复用已有开源 Qt for Python 的 QLocalServer、QLocalSocket，许可见 [Qt for Python 说明](https://doc.qt.io/qtforpython-6/licenses.html)。扩展与内置浏览器直接共用 chrome/structure.js。
