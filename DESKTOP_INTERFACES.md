# 桌面接口发现和复查

## 使用

Windows 版弦音可输入「查看 WPS 的接口」「查看微信版本」「用 Markdown 打开文件」「用 LibreOffice 导出 PDF」。导出会要求选择本机源文件和新文件，已存在的目标会被拒绝。表格、演示等仍可以使用「打开 WPS 表格」「打开 LibreOffice 演示」，浏览器可以使用「打开 Chrome 的设置」。桌面端打开文件或打开内置页只有在核实了结果时才应算作完成，目前交互端对这两类动作返回已请求。复查脚本会另做回读。

## 参考和取舍

- [OpenCLI 注册表](https://github.com/jackwener/OpenCLI/blob/main/src/registry.ts) 和 [发现流程](https://github.com/jackwener/OpenCLI/blob/main/src/discovery.ts) 将命令元数据、访问类型与具体执行器分离，支持从清单加载并延迟导入。本项目采用带来源的能力描述，Windows 上的安装和注册信息决定可选项。读取的源码文件 Git blob 前缀分别为 `232a4371`、`30347fcd`。
- [CLI-Anything 的 LibreOffice 后端](https://github.com/HKUDS/CLI-Anything/blob/main/libreoffice/agent-harness/cli_anything/libreoffice/utils/lo_backend.py) 检查真实程序、超时、返回码和输出文件。参考文件 Git blob 前缀为 `1ed698fa`。这里也验证输出结构，导出办公文件时测试还会核对样本内容。实现独立编写，不依赖两个项目运行。
- Windows 关联机制参见 [Microsoft 应用注册说明](https://learn.microsoft.com/en-us/windows/win32/shell/app-registration)，办公命令参见 [LibreOffice 启动参数](https://help.libreoffice.org/latest/en-US/text/shared/guide/start_parameters.html)。

## 调用路径

1. `desktop/interfaces.py` 按应用解析安装入口、读取文件版本、默认文件关联和 OpenWithProgids、URL Protocol、COM ProgID，检查 LibreOffice 的帮助输出。注册表只提供数据，命令字符串不会被执行。委托启动器没有自己的应用界面。按程序、路径、文件大小、修改时间和五分钟时间段复用发现结果。进程内可以强制刷新。只加载当前需要的后端。
2. 能力包含名称、后端、访问类型和依据。内置映射限制允许执行的文件类型、COM 类、启动选项和浏览器地址。文件关联不保证应用能正常打开，也不能据此推测账号操作。没有已知语义的协议只统计数量。测试会在全新离线浏览器实例核对其公开的内置页目录和实际加载结果。
3. `desktop/direct.py` 调用所选后端。同一桌面工作线程复用可用的 COM 连接，文档分别新建。连接失效可以在新建之前恢复，写入后不自动重放。关闭会话仅释放引用。普通 WPS 文字指令仍使用已有的 Writer 会话。软件打开文件和导出均使用本机明确选择的路径。
4. `bench_interfaces.py` 针对各个候选项顺序运行两遍，输入为新建样本。WPS 回读随机标记，LibreOffice 新建检查组件与独立进程，导出检查产物，文件打开匹配进程和随机标记，记录可见证据。浏览器在独立无账号环境中检查地址和文档。浏览器首次启动记在对应首个操作里。版本资源读取、扫描本身和窗口切换均不计入直接业务调用。
5. `bench_basic.py` 保留原 55 项和按应用累积的额外清单。`--front` 将选定的测试窗口临时置顶并在结束后恢复原层级，不关闭其他程序的弹窗。窗口中心可见的判定保持不变。`--window-actions` 单独测试窗口风格声明的最小化或最大化能力，每次都要观察状态变化及恢复。窗口操作不代表软件提供业务接口。
6. `desktop/trial_metrics.py` 按应用、动作和目标匹配两次结果。缺失、重复、错误组或版本混杂都会拒绝。只有两遍都成功的项目才参与成对时间中位数。核查已知能力时对比成功集合，新增通过不能抵消退步。

## 复现命令

以下命令会在前台切换应用，打开测试样本以及新建空白文档。部分窗口和最近打开记录可能保留。避免在测试时编辑测试样本。

```powershell
python -B -m unittest test_interfaces test_trial_metrics test_features test_discovery test_app_launch
python -B bench_basic.py --run --prepare --group train --repeat-all --local-ocr --front --window-actions
python -B bench_interfaces.py --live
```

省略 `--live` 可以只做发现和版本读取。数据在 `%LOCALAPPDATA%\XYBasicTrial`，分别存放于 `train` 和 `interfaces` 的独立目录。每个应用生成摘要，`operations.jsonl` 包含阶段、毫秒、结果、工具步骤和调用费用。临时样本只保留在本机。首次与复测均为单次观察，窗口状态和设备负载会影响时间。自建试验与正式评测隔离。

## 11 应用快照

开发基线为 `a127179` 的 17 个固定成功项和 26 个额外成功项。第一次复现版本 `831de24`，两遍均逐项核实全部 43 个。直接调用三轮分别为 `7ee9685` 的 14/22、`c388cb1` 的 19/22 及 `ac2e1c3` 的 20/22。以下中位数仅包含两次都成功的项目。

| ac2e1c3 测试 | 两遍通过 | 首次 ms | 复测 ms |
|---|---:|---:|---:|
| WPS 新建、写入、回读 | 3/3 | 6595 | 535 |
| LibreOffice 新建组件 | 3/3 | 6280 | 4710 |
| LibreOffice 导出 | 3/3 | 6051 | 5268 |
| 文件打开 | 5/7 | 3314 | 2277 |
| Chrome 内置页 | 6/6 | 1847 | 2017 |
| 直接调用合计 | 20/22 | 4262 | 2310 |
| 系统窗口状态改变并恢复 | 17/17 | 397 | 608 |

原 55 个目标仍通过 17 个，包含 10 个切换、6 个列出、1 个菜单。扩展入口增加到 35 个，单次页面状态下两遍均通过 32 个。LibreOffice 在编辑页找不到原有的模板入口，回到独立启动中心再完整检查该应用的 12 个扩展入口，核实其中 4 个，包括模板。按各自适用页面逐项比对，原有 43 个成功项全部复现。版本读取、系统窗口和扩展入口不计入直接调用分母。

直接业务命令通过的应用为 WPS、LibreOffice、Chrome、360 安全浏览器。Markdown 未核实文档标记，360 压缩窗口标题含样本标记但可见性未核实。豆包、哔哩哔哩、微信、QQ 未核实直接业务命令，网址导航属于宿主转交。协议存在不代表拥有可验证的调用方法。WPS 演示第二次重新连接耗时 11.58 秒，比第一次 6.85 秒慢。首次与复测均为单次读数。

冻结版本主轮及独立启动页复查合计 379 条本地记录、934 次工具步骤，耗时累加约 378 秒。模型 API 费 0 美元，未计本机、订阅及开发成本。逐项记录不上传。可将自己保留的运行目录传给 `report_interfaces.py` 的 `--baseline`、`--basic`、`--interfaces` 以及可选的 `--state`，按动作核查复现结果。

## 用户明确要求关闭时

输入或说「关闭 WPS」「把 Chrome 关掉」。只接受点名的应用，同一应用有多个窗口时先选择一个，再核对标题并确认。关闭一个窗口可能连带其中的多个标签页。切换任务、测试结束、说「关掉它」均不触发。当前覆盖有进程标识的 16 个应用，网址导航快捷方式没有独立进程。

只给复核过的窗口发一次 WM_CLOSE。遇到保存提示交给用户，程序不强杀、不代选保存或放弃、不自动重试。窗口被销毁才报告关闭，隐藏或最小化不等于释放内存。日志只记应用、动作、结果和耗时等成本字段，不写窗口标题。此功能在 Windows 桌面助手中生效，已运行的旧版本需下次启动才加载。
