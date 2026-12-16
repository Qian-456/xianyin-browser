# 弦音 XianYin · Windows 实时语音操作助手

[融合版实测结果与限制](docs/unified-results.md) · [统一命令目录](CLI_CATALOG.md) · 启动 desktop.cmd 后按 Ctrl+Shift+K 查找与执行。

**你说步骤，弦音动手。** 第一阶段的目标很具体。你说清第一步，电脑就尽快开始操作。你可以中途改口，助手要停下旧动作，按新的要求继续。
[原生办公 CLI](OFFICE_NATIVE.md) 在 Windows 上通过 Microsoft Office、WPS 或 LibreOffice 读写 XLSX、PPTX 副本。使用 `.\xy.cmd office sheet native list` 或 `.\xy.cmd office ppt native list` 查看操作。该入口独立于语音工具注册。

弦音原创代码与文档采用 [MIT 许可证](LICENSE)，允许个人和企业使用、修改、分发及商用。复制或分发软件或其实质性部分时，请保留版权声明和许可声明。第三方内容按各自许可使用，详见[架构参考与第三方声明](ACKNOWLEDGMENTS.md)。

> 「把城市选成杭州，日期改到明天。等一下，城市改成苏州，先别提交。」

这是我们用来验收的目标场景。我们会测说完指令后多久页面开始变化，改口后旧操作有没有继续，最后读回的城市和日期对不对。完整语音流程仍待验证。

**An open-source alternative to OpenAI Skydive for Windows, in development.** 弦音是独立项目，与 OpenAI、OpenDive 和 OpenSkydive 均无隶属关系。我们希望通过实时语音和本地软件接口减少等待。[技术路线对照](docs/approaches.md) · [在本机试用](#在本机试用) · [认领一个任务](CONTRIBUTING.md)

## 现在可以试什么

| 入口 | 已接入 | 还要验证什么 |
| --- | --- | --- |
| [实时语音](qwen_live.py) | 千问 Realtime 通话、打断、网页导航、控件检查和操作回传 | 连续改口时的正确率和从说完到界面变化的时延 |
| [网页操作](check_xy_web.py) | 合成网页可测试填写、选择、回读、取消和过期结果 | 真实网站的动态控件、跨页状态和登录接管 |
| [Windows 工具](CLI_CATALOG.md) | CLI 提供文件、办公和窗口等操作，部分依赖正在运行的窗口 | 每个命令能否从语音触发并核实最终结果，需逐项验证 |

执行明确指令优先使用现有工具。网页可读控件、原生接口、文件处理和视觉识别各有适用范围。我们还没有完成与 Skydive 的同条件对照，也没有证明在所有软件中更快或更省钱。

实验分支可双击 [chrome-voice.cmd](chrome-voice.cmd)，也可用 `.\xy.cmd assistant chrome voice` 在 Windows 终端直接说话，由日常 Chrome 打开 Gmail。[Chrome 实测](docs/chrome-web.md)覆盖搜索、核对链接、页内定位、滚动和表单填写。指定窗口可用 CLI 读取和切换当前标签，并在 Gmail 确认后写入和重开核验空收件人草稿，不发送。详见 [CLI 目录](CLI_CATALOG.md) 和 [延迟报告](docs/voice-latency.md)。原桌面入口保持不变。

在仓库根目录运行 `.\xy.cmd list` 查看内部工具，`.\xy.cmd office ppt edit title --help` 查看单个操作。参见 [CLI 目录、会话用法与限制](CLI_CATALOG.md)。旧版 `xianyin_cli.py` 仍然接受原有 JSON 请求。

## 你不需要懂大模型，也可以教弦音操作你熟悉的软件

当前集成分支为 `integration/executor-cli`。在 Linux 或 Windows 上，用 Python 3.12 在仓库根目录运行 `python ci_core.py`，无需模型密钥或安装桌面客户端。Linux 目前用于离线检查，桌面客户端面向 Windows。

- 熟悉网页？给 [合成网页测试](check_xy_web.py) 加一个选完就重新排序的下拉框。
- 熟悉办公软件？给 [表格回读](test_workbook.py) 加一个能揭露错误合计的例子。
- 熟悉自动化测试？给 [语音事件](test_voice_sources.py) 加一个旧操作在打断后才返回的用例。

[第一批任务、验收条件与提交方法](CONTRIBUTING.md) · [CI 配置](.github/workflows/offline.yml)

## 在本机试用

准备 Windows、Python 3.12 和 Edge。克隆仓库后，选择想试的分支，再安装该分支的依赖。

```powershell
git clone https://github.com/Qian-456/xianyin-browser.git
Set-Location xianyin-browser
git switch integration/executor-cli
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

浏览器回归测试。可以先运行 `.\.venv\Scripts\python.exe test_search_evidence.py`，在离线模拟页面上检查搜索结果提取，不需要模型密钥。
桌面回归测试。可以先运行 `.\.venv\Scripts\python.exe -m unittest test_features` 做离线检查。试用时在弦音输入「桌面」查看指令，输入「桌面 成本」查看本机操作开销。

## 需要配置哪些模型？

**体验实时语音，先配置通话面板的千问百炼密钥即可。** 网页规划可以复用同一密钥，无需另配思考模型。上面的离线测试不需要密钥。

| 想做的事 | 当前配置与范围 |
| --- | --- |
| 用语音交互（Realtime） | 在通话面板填写百炼 API Key。使用北京地域默认空间时可留空工作空间 ID。当前 [语音入口](qwen_live.py) 使用 `qwen3.8-omni-flash-realtime`，模型名在代码中指定。 |
| 为公开网页查询重新规划（Planner） | [网页规划器](planning_model.py) 优先使用通话面板密钥，也可读取环境变量 `DASHSCOPE_API_KEY`。默认使用 `qwen-flash`，启动前可用 `XIANYIN_PLANNER_MODEL` 指定兼容的百炼模型。当前请求要求 JSON 输出并关闭深度思考。 |
| 比较开启与关闭深度思考的效果 | [独立文件规划实验](evaluation/file_planner.py) 的 `thinking` 和 `plus` 分别开启和关闭 `qwen-plus` 的深度思考。此选项不改变桌面端配置。 |

文字和语音共用浏览器的网页工具。续聊默认关闭，可在「记忆」中管理。另一个可选语音入口依赖独立安装的 Brah 和本地桥接，本仓库未附带该运行环境。

### 后续方向

目前优先验证千问 Realtime 的语音交互和工具执行。更换网页规划模型名不会切换实时语音服务，也不会开启深度思考。以后再考虑把实时语音助手封装成插件。完整独立 Agent 要等长程规划通过可复现实测后再评估。

## 数据与限制

使用云端模型会产生费用。通话会发送音频，网页内容共享独立控制。需要单次确认时，「对话」页输入框上方显示折叠条，不自动打开侧栏或切换标签。点「查看共享内容」预览，再选择仅发送一次或取消。可用 English / 中文 切换共享控件语言，设置会保存在本机，网页原文保持不变。

For one-time page sharing, open the chat tab (对话) and select English. Choose Review to see the snapshot, then Send once or Cancel. Ignored requests expire without sharing the snapshot. Website verification is separate.

独立选站实验未接入普通对话。遇到登录、验证或受限页面由用户处理。可取消任务。页面操作可能改变网站状态，建议用测试账号和模拟表单验证。

千问收到验证或拒绝时会保留原页面。只有能核对当前用户原话、且不限定来源的公开查询，才会尝试独立来源。没有可用转写或必须在原站完成时，交给用户处理。具体实现范围见 [迭代记录](ITERATIONS.md)。

## 怎样衡量操作速度

从用户说完到首个正确的界面变化、两步之间的等待、打断到停止旧动作、核验通过的总耗时分别计时。模型返回动作不代表界面已改变。失败和重试也计入总成本，再除以核验通过数。没有成功任务时不计算每次成功成本。

## 复杂检索与网页交互实验 · 2026-12-16

弦音接入模拟表单工具后，首次完整运行有 **8/15** 道交互题在提交后出现新的成功提示。修正单选分组、下拉菜单和弹窗处理后，复测 6 道未通过题，又通过 3 道。两轮按题去重共 **11/15**，尚未用新版完整重跑。

复杂检索仍是短板。BU Bench V1 开发集里有 30 题提供参考答案，B 方案精确匹配 **0/30**，历史 GPT-Realtime-2.1 为 **1/30**，最初的千问 Realtime 为 **2/30**。这些是本地评测，未运行官方裁判。

后续用两组各 5 题做小样本实验。第一组 4 道参考题命中 2 道，其中 1 道推导有误。换一组题后仍为 0/5。两组均未计入上面的冻结基线。

[查看 75 题分类结果、小样本实验、用量和复核方法](evaluation/results/2026-12-16.md)

## 我们怎么测试

**浏览器**参考 [BU Bench](https://github.com/browser-use/benchmark)。V1 的 100 题按类别固定为 75 道工程开发题和 25 道阶段验证题。下面的题号按 V1 原始顺序从 **1** 开始，表示分组，不代表通过。V2.1 的 200 题留作独立正式测试。

| 类别 | 开发题号（每类 15 道） | 验证题号（每类 5 道） |
|---|---|---|
| WebBenchREAD | 2、3、4、5、6、8、10、11、12、14、15、16、17、19、20 | 1、7、9、13、18 |
| OM2W2 | 21、22、24、27、29、31、32、33、34、35、36、37、38、39、40 | 23、25、26、28、30 |
| InteractionTests | 41、42、45、46、47、48、49、50、51、54、55、56、57、58、59 | 43、44、52、53、60 |
| GAIA | 61、62、63、64、65、66、68、70、71、72、73、76、77、79、80 | 67、69、74、75、78 |
| BrowseComp | 82、84、85、86、87、89、91、92、93、94、95、96、97、99、100 | 81、83、88、90、98 |

[查全部 100 题的脚本序号、原始下标及 task_id](BU_BENCH_V1.md) · [评测方法与防过拟合约定](EVALUATION_PLAN.md)

**桌面**先在 [15 个本地应用](basic_split.json) 上探索通用操作方法。用 11 个应用开发，固定代码后换 4 个应用检验。另有 [OSWorld](https://os-world.github.io/) 开发集本机接口覆盖实验，详见[迭代记录](ITERATIONS.md)。我们保留失败项，不把测试题写进提示词或技能。

## 回归检查

运行 `python execution_test.py` 和 `python test_replanner.py`，后者使用本地测试页面和模拟规划结果。仓库不包含评测题库、用户配置、浏览历史和运行日志。评测脚本的通过率不能代表桌面语音端的成功率。

## 本机桌面试验

在助手中输入「桌面」。见 [操作说明](DESKTOP_GUIDE.md) 与 [首轮实测和限制](DESKTOP_RESULTS.md)。
## 实验分支的本地文件执行器

在独占、可丢弃的样例目录上使用 Python 3.12。调用方指定根目录，每次从标准输入接收一个 JSON 对象。PowerShell 示例

```powershell
$demo = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
'{"actions":[{"op":"mkdir","dst":"reports"}]}' | python xianyin_cli.py --root $demo.FullName
'{"actions":[]}' | python xianyin_cli.py --root $demo.FullName
```

允许 mkdir、copy、move、write_text、zip 和 csv_report。只接受相对路径，遇错停止，已成功的操作保留。输出含已执行数量、首个错误和目录快照。禁止传入个人目录、并发写入目录或不可信归档。路径检查不能替代操作系统隔离。

实验接口 `evaluation.file_planner.solve(root, task, cwd, arm)` 使用合成目录和逻辑工作路径，arm 可选 rt、plus、thinking。需要 websockets 和 DASHSCOPE_API_KEY，会发送任务和目录元数据并产生费用。文件规划实验只公布前五种动作，表格汇总另做本机测试。每题最多三次决策，调用方可用 record 保存轨迹。用 review=False 复现基础对照。默认在模型结束且目录未变化时复核，可用 fallback 指定复核模型。模型停止后仍需独立检查目标。日常语音入口不自动调用此实验。

### 千问语音连接排查

「取消连接」表示正在拨号，看到「已接通」再说话。断开后状态栏保留原因。若默认代理路径连接超时，并且网络允许直连，可在启动前为本次 PowerShell 会话设置 $env:XIANYIN_QWEN_DIRECT='1'，然后运行 .\desktop.cmd。仅当 Qt 返回可直连选项时，千问语音 WebSocket 才使用直连。默认沿用系统设置，网页和规划请求不受此选项影响。

### 实时语音的补充和回声处理

桌面通话识别到明确未说完的公开搜索时，短暂保留条件，最多等 12 秒连接下一段短关键词。明确取消、超时或手动打断会清除待补内容。以界面显示的实际搜索词核对结果。语音端点提交后，如果转写迟到，最多等待 1.2 秒再释放模型返回的事件。

麦克风保持可打断。客户端仅在内存保留最近约 600 ms 的助手播放参考，用于估计并减去与麦克风高度相似的信号。此功能无法保证消除混响或同时说话时的回声，也不区分说话人的身份。必要时使用耳机。

### 通话提示和搜索

「提示音」控制千问接通、挂断和连接失败的短音，以及验证通过后的本机播报。语音面板和悬浮球通过动效区分连接、聆听、检测到讲话、思考、播放和静音。桌面普通搜索默认必应，可从左上角菜单切换为 Google，设置保存在本机。可明确指定「谷歌搜索」「必应搜索」「百度搜索」。千问同一轮语音在 12 秒内重复打开已成功加载的同一搜索地址时，若页面未切换且已停止加载，重新检查当前页面，避免重新导航。网页仍在内置浏览器中打开。

遇到网站安全验证需本人处理。普通浏览在原标签页上最多等待五分钟，间隔约 1.25 秒检查一次，只在验证页或原请求地址连续两次确认内容可读后提示并在本地列出最多四条可见标题或短摘录。取消或切换标签页停止自动复查，也可以手动点复查。未自动重放原操作。登录和拒绝访问不触发自动播报。

接通时播放一声短铃。同一千问通话中验证完成时，弦音发送英文 verification_passed 状态并主动请求一次回复，语言优先遵循用户指定，其次沿用用户最近使用的语言。仍有待返回的工具调用时使用原调用编号，本地导航无编号时在空闲通话中临时更新系统指令。先响短铃，本地读取后默认只报告状态和摘录数量。「记忆」中单独开启本次运行的验证后共享时，原工具结果可附最多四条标题或短摘录，每条最多 100 字符。无调用编号时不附带网页内容。通知回复禁止执行工具。该回复可能产生模型费用。提示音开关控制短铃，未接通时仅本地显示结果。旧版 Tina 录音不再自动播放。如需单独生成录音，可在设置好 DASHSCOPE_API_KEY 的本机终端运行 python generate_voice_cue.py --generate，发送固定朗读任务给千问，可能收费。脚本不采音，校验返回转写和 WAV 格式后保存到 %LOCALAPPDATA%\BrowserAssistantOrb\cues\verified-tina-v1.wav。已有文件默认不覆盖，重新生成需另加 --replace。启动或重启弦音以加载缓存。缺少或损坏缓存时，保留铃音和文字。本地音频播放不请求模型，录音资产不随仓库分发。

### 通用网页结构与 Chrome 试验扩展

内置浏览器使用 browser_inspect 读取视口中的结构与可用操作。优先按用户最新目标选择一步，变化后重新观察。编号绑定页面节点，最多 60 秒，换轮后需重新观察。支持详情展开收起、ARIA 标签切换、已聚焦网格、列表框或应用控件的方向键。方向键事件可能被网页忽略。没有操作编号的控件仅供参考。Canvas、跨域框架内部和自绘控件无法通过这套读取器理解。结构最多 40 项、1100 字符。预览中可能包含私人信息，请核对再共享。

Windows Chrome 试用步骤

1. 在 chrome://extensions 开启开发者模式，加载本仓库的 chrome 文件夹，复制扩展 ID。
2. 在仓库根目录用安装了 PySide6 的项目解释器运行 python register_chrome.py 扩展ID。只注册当前用户的 Native Messaging 主机，限定该扩展。可用 python register_chrome.py --remove 注销。移动仓库或更换解释器后需重新注册。
3. 打开弦音「记忆」中的本次运行 Chrome 接收开关并接通千问。在 HTTPS 页面点扩展，预览并允许共享本次结构，保持面板打开，45 秒内说「看看 Chrome 页面，展开配送说明」。该授权允许模型读取这份结构，未申请全站后台读取权限。
4. 扩展显示建议后核对目标，确认才执行一步，随后本地刷新结构。关闭面板可放弃。若要把新结构交给模型，再次授权。原页面登录态由 Chrome 管理，本地桥不读取 Cookie。此版未提供 Chrome 后台托管。

## 许可与联系

弦音原创代码与文档采用 [MIT 许可证](LICENSE)，允许个人和企业使用、修改、分发及商用。复制或分发软件或其实质性部分时，请保留版权声明和许可声明。第三方内容按各自许可使用，详见[架构参考与第三方声明](ACKNOWLEDGMENTS.md)。

**合作联系**　欢迎交流应用适配、联合开发和企业部署支持。邮箱 [qianjingchen76@gmail.com](mailto:qianjingchen76@gmail.com) · 微信 `lumoabc123`。按 MIT 许可使用弦音无需事先联系。
