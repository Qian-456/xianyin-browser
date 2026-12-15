# 千问双组对照与本地回放

## 小样本证据实验

`python evaluation/replay_facts.py DATA OLD NEW 1 2 3 4 5` 在已完成的只读开发题回放上试验带编号的原文摘录。替换为 5–10 个开发序号。仅从加载成功的公开页抽取片段，按需付费调用千问。程序核验输入数值是否出现于引用行，不自动证明其含义或公式正确。未重跑浏览器，消耗单列。

`leads` 在 early 的基础上允许相关原文引导下一个子任务。leads 只存未核验线索，attempts 记录共享尝试次数。后续步骤与尚未核实的前置步骤共用尝试次数，不把关键词重合当作评分依据。

在 direct 上逐项增加的模式有 `follow`（搜索结束时检查相关未读候选）、`numeric`（保留相关单位片段）和 `early`（单一图表时长核算）。回放的 final_read 记录补读，early_finish 记录是否提前完成。

`XY_RESEARCH_MODE` 还支持 `ranked`（历史候选排序）、`source`（指定来源与原文核验）、`direct`（在 source 上优先检索明确命名的页面）。这些模式相互独立，核验失败的草稿不计入通过数。

在 PowerShell 中设置 `$env:XY_RESEARCH_MODE='evidence'` 后使用 B 入口。默认 B 不变。对 5–10 个固定开发题分别运行同一标签，换版本使用新标签。运行 `python evaluation/sample_metrics.py DATA 1,2,3,4,5 OLD NEW`，其中示例序号替换为实际开发序号。输出依次给出 Realtime 输入、输出、Plus 输入、输出和其中缓存输入。seconds 是逐题耗时之和，span 含并行和任务间隔。没有参考答案的题单独核实。用完清除该环境变量。

在本机数据目录执行 `python PATH/baseline_report.py . base75d86 private-baseline75 forms2 forms3`，使用已有进度、回放和人工复核记录生成 CSV 与 HTML。可选的补测标签单独统计。使用 `python PATH/trace_waste.py private-xy-base75d86-B` 估计重复动作相关调用量，不等于可节省量。PATH 为本目录路径。

B 的 InteractionTests 入口仅接受指定模拟域的单条挑战页地址。使用合成资料，预检失败不提交，仅在提交前后出现新的成功提示时记为页面通过。该指标与参考答案精确匹配及官方裁判分开。

## 降本实验

执行 `python evaluation/trace_cost.py DATA` 生成逐题超时和循环诊断。按请求发出到日志清理估算最后未完成请求的等待，包含清理时间。110 秒预算从初始导航后开始检查，执行秒还包含建连和初始加载。超出 110 秒列仅用于比较墙钟时间。重复查询按小写及空白归一，新增链接依赖可见候选 URL，页面内容价值需要另行判断。

`python evaluation/test_compact.py DATA` 离线测算同一串已加载页面的累计字符，不调用云模型。全历史按每步重传先前页面计算，压缩组只取有限条候选和正文片段，加一次独立收尾。未模拟真实决策和完整提示，字符降幅不能直接换算成计费节省。

`compact_trial.py DATA 序号...` 是只读训练实验，需要百炼账户，会产生费用。无指定网址时由 Realtime 发起首次搜索，Plus 每步更新待办，独立请求根据正文片段生成候选答案。默认不设整题时间或固定步数上限。单次网络请求仍有超时。连续两次搜索后优先读取新候选，连续三次无进展停止。遇到登录或受限内容停止浏览。仅在开放研究任务允许时排除拒绝访问或要求验证的站点，改查其他公开来源。引用编号检查不能证明事实正确。

在 DATA 下保留 private-filtered，--resume 和 --recover 依次读取之前的观察并分别写入新目录。只对无指定网址的同一训练题续跑。用 `python evaluation/review_compact.py DATA` 离线查看，包括旧版 private-unlimited。统计需累加各段用时和 usage，未返回 usage 的失败请求费用未知。续跑用于诊断，正式对照应使用新目录独立运行。

每题独立维护搜索集合与访问记录。搜索忽略大小写和多余空白，网页只移除常用跟踪参数。每轮向模型提供最近 8 个操作摘要、最后一次搜索及至多 3 个候选。待办清单不再按条数截断，单轮模型输出上限 1024 token。

仅适用于已准备好固定 V1 训练集的本地环境。工作区数据目录由参数传入，仓库不包含题目、分组清单、答案或运行轨迹。目录中的 split_v1.py 必须来自可信的本地工作区，它返回已固定的 75 道开发题。需要项目依赖、evaluation/requirements.txt 和已安装的 Edge。

## 流程

- 先检查分组与版本，确认无其他进程使用相同输出目录。运行时通过环境变量 DASHSCOPE_API_KEY 提供密钥。
- 在仓库目录运行 `python evaluation/compare_todo.py DATA pilot 6`。DATA 替换为数据目录。首批取固定列表每类第一题。首批记录页面、动作、回复和用量，无原始消息流。
- 汇报首批后运行 `python evaluation/traced_run.py DATA 8`，两个组并行完成剩余各 70 题。已完成记录跳过，模型和工具代码指纹不一致时拒绝混合。单组使用 qwen3.8-omni-flash-realtime，另一组额外使用一次 qwen-plus，清单只能从固定标签中选择，不具备执行权限。单题 110 秒软预算从初始导航后开始，每轮完成观察才检查，不设固定步数。
- 运行 `python evaluation/ab_report.py DATA` 汇总。需要本地的逐题配对.csv 和 private-replay 历史记录。使用 task_id 联结，开放题无实质结果计未过，有答复标为待核。事实题使用规范化答案匹配，交互题核验页面成功信号。仅在官方模拟表单上允许一次提交。合成验证码交给用户处理。成绩不等同桌面语音端到端结果或官方排名。
- 使用 `python evaluation/inspect_run.py DATA` 查看本地只读对照。回放只读取记录，不能重放提交动作。原题在查看时按编号从本地题集加载。日志可能含网页摘录、搜索词和合成表单内容，保存在本地，不可提交分享。逐轮消息缺失会标注，清单输入可根据模板重建，清单输出不能据此推断。

首批两组各 1 题确认通过，单模型另 1 题待核。旧千问及上次复测在同五题也是 1 题通过。首批覆盖 5 个类别，样本不足以推断差异。日志写入已增加线程互斥，正在运行的旧进程仍用原写入方式，可能存在缺行。
## 弦音内置浏览器的编排对照

更新后的 B 采用单缺项调度，支持 OM2W2、WebBenchREAD、GAIA、BrowseComp 四类固定训练题的公开只读任务。有明确公开网址时先读指定页，其余由 Realtime 发起查询。每轮仅让模型更新当前项，连续五次尝试未解决且无正文匹配或路线进展时暂存该项。未设整题截止。能力注册和参数规范化见 capabilities.py，公开会议目录及地图工具见 specialists.py。学术目录来自 Paper Copilot paperlists，缓存于 DATA/private-catalog，回放中记录源地址和 SHA256，目录属于第三方资料。网址出现、字段存在及词项重合只用于筛查，仍需核实内容。路线解析当前偏向英文页面及美国地址。离线检查另运行 test_focus.py。原先的批处理实验保留在 batch_baseline，历史说明见下文。

实验入口为 `python evaluation/compare_bc.py DATA B 16 TAG`。B 或 C 分别指定轻量编排或 Deep Agents。仅使用固定 V1 开发集，运行前确认允许公开检索。B 另支持上文限定的模拟交互页。TAG 使用新的字母数字标识，禁止覆盖旧回放。并行运行时每个进程独占一个窗口。依赖见 requirements-bc.txt，另需原桌面与评测环境、百炼环境变量。不会修改默认语音入口。

### 历史 run3 配置

两组均通过 app.Browser、Pages.add 与 ResearchPage 打开独立临时标签页，使用只读请求拦截和页面正文抽取。Realtime 生成第一次查询，后续使用关闭思考的 qwen-plus。两组都有搜索、阅读、链接定位、正文检索。暂未接地图路线、PDF 或视觉工具。B 支持增量父子任务、来源 ID 检查、按状态开放检索提示、批量顺序操作和独立收尾。任务树只检查来源存在，不能证明事实。C 通过 create_deep_agent 与 StateBackend 工作。工具停止后禁止继续规划，若仍需收尾则调用共同的证据综合函数，标记 fallback。成功返回不等于题目通过。

每题记录从启动 Realtime 到产生结果的时间，含网络与执行，排除窗口初始化、导入和退出。每次 Plus 返回后及每次工具动作后写入 DATA/private-xy-TAG-组别，保存模型输入输出、usage、观测正文和链接。未完成记录只统计已落盘请求。工具重复请求不会重新导航。局部停滞检测依据新来源、任务关键词覆盖以及 B 新完成字段，可能误停。没有整题时限。诊断时若使用不同浏览器或配置，不将其视为同条件架构比较。

离线运行 `python evaluation/test_bc.py` 和 `python evaluation/test_compact.py`。使用 `python evaluation/review_bc.py DATA` 查看本次两题，附加 --stats 输出用量。原始回放仅供本机查看，禁止提交。审核时核对答案是否覆盖所有要求、引用实际出现且能支持结论。

## BU V1 开发集只读检索渠道对照

仅在 compare_bc.py 的 B 组、XY_RESEARCH_MODE=leads 下使用 XY_BU_SEARCH=qwen 或 dual。未设置时沿用 bing。每次合规搜索使用原始关键词，qwen 只向北京百炼原生接口请求 qwen-plus turbo 的 HTTPS 来源，dual 同时发起 Bing 和千问，等两路结束后交错合并，沿用原有去重、排序和真实页面阅读。来源数量和网页正文分开统计，模型生成内容不作证据。需要已授权的 DASHSCOPE_API_KEY，涉及额外模型与搜索工具费用。此开关不改变桌面通话。

离线执行 python evaluation/search_metrics.py DATA POSITIONS OLD NEW DUAL。POSITIONS 使用逗号分隔的 5 至 10 个不同开发序号，标签分别指向已完成的同题 B 组运行。统计用量顺序为 Realtime 输入、输出、Plus 输入、输出、其中缓存。包含原生搜索请求。模型沿用 sample_metrics.py 的单价假设，另按每次 turbo 0.003 元计费，不抵扣免费额度。missing_usage 非零时金额只覆盖已返回用量。
