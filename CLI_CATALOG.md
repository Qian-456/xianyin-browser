# 弦音内部 CLI 能力目录

[xy.cmd](xy.cmd) 和 [xy.py](xy.py) 复用现有业务代码。198 个叶子来自 [xy_catalog.py](xy_catalog.py)，执行分为[本地操作](xy_local.py)和[窗口会话](xy_session.py)。叶子数量表示命令路径数，不代表 198 个独立后端或语音已全部接入。

### 文字快捷匹配

桌面对话勾选「快捷指令」后手动发送，或在终端运行 `xy.cmd do "打开邮箱"`。支持常用网站、邮箱、公开关键词搜索、日期偏移、间隔与比价。匹配失败保留输入并给出候选，不执行排名第一项。普通模式和 xy search 不变。Chrome 请求不代表已加载。

`xy.cmd assistant chrome talk --fast on` 可选用同一规则处理完整语音转写，仅限固定站点、邮箱和计算。要求转写与提交的音频项目一致且在首次 response.done 前，无完整转写或未命中照常走模型。命中后终止该轮连接，仅显示本地结果，不再处理同轮模型工具。转写仍依赖实时服务，不承诺节省模型费用。默认 off。

### 统一操作窗口

Ctrl+Shift+K 清空搜索显示全部操作。选中后填写参数，确认才分发。终端专用项只提供帮助。文字快捷模式支持冻结首行、第2段加粗、第1段居中、第2段双倍行距、第1段设为一级标题和第1页移到第3页。选文件后确认创建副本。终端可用 `xy.cmd do "第2段加粗" --root work --src a.docx --dst b.docx`，表格同时指定 --sheet。

## Chrome 直连实验

通过 `xy.cmd assistant chrome talk` 手动开始网页语音，每次回车授权一轮。详见 [实测与确认机制](docs/chrome-voice.md)。

在 Windows 终端运行，无需 xy session 和内嵌浏览器。复用 browser_handoff.executable 查找本机 Chrome，复用桌面千问配置和 16 kHz PCM。首次按回车同意实时发送音频，看到提示再说话，句末回车提交，Esc 取消。确认预览后输入大写 DRAFT 才会在 Chrome 打开 Gmail 写信页，收件人留空。URL 可能进入历史，仅用非敏感测试内容。默认交接不核对页面，不查联系人，不发送。浏览器账号由用户核对，requested 只表示交接请求。

```powershell
.\xy.cmd assistant chrome list
.\xy.cmd assistant chrome open --target 邮箱
.\xy.cmd assistant chrome voice
```

### 使用已登录的 Chrome 当前标签页

新增 Windows UI Automation 路径，依赖 pywinauto 与 pywin32，不启用远程调试，不读取 Cookie。标题和页面文字可能包含个人资料，仅在本机输出，勿贴入日志或发送给模型。先运行 tabs，在输出中选择窗口编号。下面的编号仅为示例。

```powershell
.\xy.cmd assistant chrome tabs
.\xy.cmd assistant chrome current --window 1234
.\xy.cmd assistant chrome read --window 1234 --host example.com --confirm READ --query Example
.\xy.cmd assistant chrome scroll --window 1234 --host example.com --direction down
.\xy.cmd assistant chrome select --window 1234 --index 0 --title "Example Domain"
.\xy.cmd assistant chrome voice --window 1234
```

select 检查从零开始的序号和完整标题。read 取辅助功能树文档前 8000 字再过滤，可能含页面摘要、不可见文字或重复内容。仅在明确授权时使用。scroll 只对支持滚动模式的文档生效。多文档、最小化、权限或页面结构变化可能导致无法核验。

voice 指定窗口时先让 Gmail 成为该窗口的当前标签。语音只向千问发送口令。确认预览并输入 DRAFT 后，在当前账号进入草稿列表、检查可见同名项、新建、写入、保存并关闭、重新打开核对。不会设置收件人或发送。重复检查仅覆盖已加载列表，失败时先人工查看草稿，切勿盲目重试。无窗口编号时仍沿用旧 URL 交接。

分步调试先 compose，确认空编辑框后 write，然后 check、save、drafts、reopen。全部指定 --window。write/check/save/reopen 另需 --confirm DRAFT 及标准输入一行 UTF-8 JSON，字段为 recipient（仅称呼）、subject 和 body。write 仅接受空白编辑器，check 和 reopen 返回匹配布尔值。save 只点击精确的保存并关闭控件，重开后才核验持久化。现有编辑器、同名项、收件人或不匹配状态会阻止相应步骤。首次实测与边界见 [实测记录](docs/chrome-draft.md)。

### 通用网页命令

通过 xy.cmd 的 assistant chrome 命令使用日常 Chrome，无需弦音内置浏览器。当前通过 Windows UI Automation 操作已选标签。这些命令未注册进邮件语音会话。用 tabs 找到窗口，以下 1234 为示例值。

```powershell
.\xy.cmd assistant chrome search --query "python documentation tutorial"
.\xy.cmd assistant chrome links --window 1234 --host www.bing.com --confirm READ --query "Introduction to Python"
.\xy.cmd assistant chrome follow --window 1234 --host www.bing.com --name "Introduction to Python" --url "https://docs.python.org/3/tutorial/introduction.html" --confirm OPEN
.\xy.cmd assistant chrome find --window 1234 --host docs.python.org --query "Lists" --confirm READ
.\xy.cmd assistant chrome visit --url "https://www.selenium.dev/selenium/web/web-form.html"
.\xy.cmd assistant chrome controls --window 1234 --host www.selenium.dev --confirm READ
.\xy.cmd assistant chrome fill --window 1234 --url "https://www.selenium.dev/selenium/web/web-form.html" --field "#my-text-id" --value "演示" --confirm APPLY
```

visit、search、follow 通过已安装的 Chrome 打开目标，requested 仅表示发起。Chrome 决定在哪个窗口打开，请重新核对当前页。搜索只用公开关键词。links 检查前 500 个链接，最多返回 40 个，follow 要求唯一文字目标和匹配的网址，打开解析出的公开 HTTPS 地址。不会在网页上盲点同名按钮。find 检索前十万字，最多检查 1500 个文本控件，in_view 才表示已观察到命中控件与页面视口相交。

controls 返回可定位的字段名或 #编号。fill、choose、toggle、radio 均要求窗口、完整 URL、字段与 APPLY。choose 的 value 为选项文字，toggle 指定 on/off，radio 不传 value。修改可能触发网页自动更新，确认后再执行，只用于获准的非敏感字段。最小化时先恢复窗口，操作后等待回读稳定；未核实不要直接重试。命令行参数可能进入历史记录。参见 [Chrome 实测记录](docs/chrome-web.md)。

## 如何浏览

在 PowerShell 的仓库根目录运行下面的命令。也可以用项目 Python 执行 `python -B xy.py` 加相同参数。目录缩进表示路径，逗号分隔同级叶子。list 只返回直接子项，help 与 --help 均可用，search 查本地命令。目录查询无需启动 Qt 或模型。

```powershell
.\xy.cmd search 冻结首行
.\xy.cmd search 按大小找文件 --limit 3
.\xy.cmd list
.\xy.cmd office list
.\xy.cmd office ppt edit list
.\xy.cmd office ppt edit title --help
.\xy.cmd help office sheet report from-csv
.\xy.cmd web form list
```

本地文件操作要求明确传入隔离单写者目录，输入输出均为相对路径。以下示例需要在 work 内预先放好自己的副本。PPT 编号从 1 开始，报表生成 ODS，转 XLSX 另需 LibreOffice。

```powershell
.\xy.cmd office ppt edit title --root .\work --src in.pptx --dst new.pptx --slide 1 --text 月度汇报
.\xy.cmd office sheet report from-csv --root .\work --src data.csv --dst summary.ods --group-by 地区 --amount 金额
.\xy.cmd office sheet ods read --root .\work --src summary.ods
.\xy.cmd office export xlsx --root .\work --src summary.ods --dst summary.xlsx
```

### 会话操作

`session_required` 表示需要先运行 `.\xy.cmd session`，在它明确打开的窗口选择目标，再在同一终端每行输入一个 JSON 字符串数组。没有后台端口，不接管其他已开的窗口。关闭窗口退出。不要将不可信文本直接传给终端。

```json
["web","form","list"]
["web","page","inspect"]
["web","form","filters"]
["web","form","fill","--field","城市","--value","杭州"]
["assistant","voice","interrupt"]
```

页面表单沿用现有确认框，支持可见的单选下拉框和日期、数字、搜索及普通文本输入框（文本框不含指定自动填充用途的字段）。先观察页面再填写。会话 JSON 返回 id，异步网页操作可能有同一 id 的多条回执。requested 只表示交给窗口，桌面、报告、下载等以界面反馈和产物为准。observed 为观察，verified 才表示通过指定核验。unverified、blocked 和 error 均不能视为完成。遇到未核实的写入先检查副本或页面。独立文件动作一旦开始不会随语音打断回滚。ready 表示可分发，具体软件、窗口、文档和依赖仍需运行时检查。

下表标记保留原功能来源，当前是否需要窗口以对应 --help 为准。

| 标记 | 现状 |
|---|---|
| N | 通过 [原生 Office CLI](OFFICE_NATIVE.md) 指定 microsoft / wps / libreoffice，操作可信副本 |
| C | 已有独立 JSON CLI 动作，括号内为原操作名或参数 |
| D | 桌面助手已接入，可能需要选文件、授权、绑定窗口或已安装软件 |
| W | 需要弦音浏览器或助手会话，部分操作只有界面入口 |
| T | 会话内的文字调试或受限测试入口，不保证可通过语音调用 |

## office · 办公文档

```text
office
  session  N  连接已打开文档，按行接收 JSON，直接修改，详见 OFFICE_NATIVE.md
  ppt
    layout
      textbox, notes  C  文本框与备注
      inspect, background, style, reorder  C  查看形状、背景、文本样式与页序
    image
      insert, move, resize, align  C  图片插入、移动、缩放及水平对齐
    native
      read, text, style, move  N  列出对象、修改文字、设置样式与位置
      table-cell, notes, add-slide  N  写入表格、演讲者备注、追加幻灯片
    text
      read           T  按页读取 PPTX 文字
      replace        T  定位唯一匹配页，在副本替换文字
    edit
      title          C  修改标题占位符，可参考另一页标题样式与位置 (pptx_edit / title)
      content        C  修改正文占位符 (pptx_edit / content)
      table-row      C  替换整行单元格文字 (pptx_edit / table_row)
  sheet
    xlsx
      pivot, chart, copy-range  C  分组透视、图表和常量复制
      inspect, range, fill, formula, style  C  工作表、区域、公式重算与底色
      read, write, freeze, sort, filter  C  单元格与简单表操作
    native
      read, write, formula  N  读写矩形区域，单格汇总公式与重算
      style, format, sort  N  字体和对齐、数字格式、按数值列排序
      clear, rename  N  清空区域内容、重命名工作表
    ods
      read           T  读取支持的 ODS 工作表与行
      replace        T  在副本中单次替换
    report
      from-csv       C,T  按列分组、金额汇总、可选最低值，生成 ODS 明细与汇总 (csv_report)
  doc
    docx
      table, list-items  C  文末表格与列表
      inspect, spacing, style  C  查看段落、行距及文字样式
      font, paragraph, heading  C  正文段落字体、对齐及标题级别
    odt
      read           T  读取支持的 ODT 段落
      replace        T  在副本中单次替换
    wps
      launch, new    D  打开 WPS 文字、新建文档
      write, append  D  写入或追加文字，受目标窗口限制
      save           D  按现有计划保存并检查 DOCX
  suite
    wps, libreoffice  D  请求打开文字、表格或演示组件
  export
    xlsx             D  ODS 转 XLSX
    docx             D  ODT 转 DOCX
    pdf              D  ODT、ODS、ODP、PPTX、DOCX、XLSX 转 PDF
```

- **PPT** 见 [占位符编辑](desktop/presentation.py)、[按页读取和替换](desktop/slides.py)、[桌面路由](desktop/service.py)。text 仅接受弦音简版结构，edit 使用 python-pptx 处理受支持的实际文稿。结构化编辑页、表、行从 1 起算。表不唯一时指定表序号，拒绝合并行、列数不匹配或占位符歧义。标题参考样式仅用于标题。回读文字不能证明字号、项目符号、备注或排版正确。
- **Excel 与 Calc** 见 [报表](desktop/workbook.py)、[ODF 读写](desktop/office.py)、[转换](desktop/direct.py)。用 sheet 统一表格能力。XLSX 基础编辑见下文，公式填充支持有限重算，支持基础图表生成。CSV 汇总应回读明细、组数与总额。
- **应用依赖** 见 [WPS 指令](desktop/wps_intent.py)、[文字执行](desktop/wps_writer.py)、[组件分发](desktop/feature_run.py)。export 依赖本机 LibreOffice。打开组件、完成文件写入、渲染保真分别核验。文件格式转换只在 export 注册一次。

## web · 浏览器

[网页指引](page_guide.py) 依赖当前 Qt 页。web guide scan 获取最多 40 个可见按钮或链接，
web guide show --target 12345-1 使用原样编号，框选约 6 秒。web guide clear 清除并作废编号。
重扫、切页、打断或 45 秒后失效。以回执 data.status 为准，stale 需重新观察，ambiguous 需人工辨别。
不发送截图或表单值。仅支持主文档，不能判断不接受鼠标事件的遮挡层。

```text
web
  search
    results  W  当前页标题链接候选
  element
    locate, click  W  屏幕定位、确认点击普通按钮
  tab
    new, switch, close, restore  W  新建、切换、关闭、恢复标签页
  guide
    scan, show, clear            W  当前页列编号、框选、清除，不点击
  page
    extract, wait, verify  W  提取、等待与检查可见文字
    open, query                  W  打开安全网址、发起站点或公开搜索
    inspect, read                W  页面观察、按字段规则读取
    find, scroll                 W  页内查找、上下翻页
    bookmark, export-pdf         W  收藏、保存当前网页为 PDF
    handoff                      W  将可转交网址交给外部浏览器
  link
    enumerate, follow            W  列出链接、定位并访问
  form
    inspect, filters             W  查看控件、列出筛选项
    fill, select                 W  填写或选择单字段
    batch, filter                W  批量填写或设置筛选
    candidate, date              W  点选候选、日期
    verify                       W  现有写入后的延迟回读步骤
  research
    query, resume, cancel        W  公开查询、人工处理后复查、取消
  collect
    pick, save-rule, forget      W  选取页面字段、保存或清除站点规则
    scan, verify, copy           W  采集、核查、复制表格结果
    report                       W  按现有页面规则整理报告
    download                     W  支持的 GitHub 仓库、arXiv、JOSS 资料
    translate-paper              W  已下载论文的翻译入口，依赖本机配置
  demo
    manual, play, stop           W  已适配页面的手动操作、自动演示和停止
```

- [标签页](browser_tabs.py)、[导航](navigation.py)、[网页读取](web_actions.py)、[表单](form_controls.py) 依赖当前 Qt 页面及异步回调。绑定原标签、页面代次、任务标识，跳转后重取观察。外部打开网址不能自动带回结果。点选成功仍需检查页面变化。
- [助手路由](companion.py)、[资料解析](fetch_public.py)、[重规划](replanner.py)、[手动操作](manual_controls.py)、[演示](tile_player.py)。网页 query 访问网站，能力目录 list 只读本地元数据。隔离模拟表单的评测能力不自动计入产品。

## 其他分组

```text
file
  find, rename, batch, undo  C  搜索排序、改名、批量加前缀和撤回
  inspect                          C  空 actions 返回目录状态，含 ZIP 成员摘要
  mkdir, write-text                C  新目录、新 TXT (mkdir, write_text)
  copy, move                       C  工作区内复制、移动 (copy, move)
  open                             D  按名称或选择打开本地目标
  mail
    backup                      本地 EML 逐封归档回读
  settings
    vscode, vlc             本地 JSON 或 vlcrc 配置副本
  notes                            T  检查 Markdown 或 TXT 笔记
  zip
    pack                           C,T  打包新 ZIP (zip)
    inspect                        T  检查压缩包
desktop
  guide
    circle, arrow, highlight, clear  W  屏幕提示和清除
  app
    version, interfaces            D  查询已识别应用的版本和接口
    launch, switch, close          D  启动、切换、显式请求关闭
    open-file                      D  指定应用打开所选文件
  feature
    enumerate, locate, open        D  列出入口、定位、打开受支持功能
  window
    minimize, maximize, restore    D  最小化、最大化、还原
    enumerate, bind                T  查看和绑定测试窗口
    preview, controls              T  预览和 UIA 检查
  notepad
    inspect, replace-line          D  混合、视觉、学习模式，限定记事本
    quick-input, background-copy   T  后台测试副本快速输入、核对后导出 TXT
  skill
    show, clear                    T  查看或确认清空本机桌面技能
  cost                             D  查看操作成本
media
  image
    resize                     本地 PNG/JPEG 等比缩放为 PNG
  inspect                          T  检查支持的图片和视频
  shotcut
    build, inspect                 T  生成 MLT 工程、读取时间线帧区间
assistant
  chrome
    talk, visit, search, links, follow, find, controls, fill, choose, toggle, radio  日常 Chrome 网页
    tabs, current, read, scroll, select, compose, write, check, save, drafts, reopen, open, voice                    Chrome 邮箱与终端语音草稿
  apps
    coverage                    本地应用能力与缺口查询
  voice
    interrupt, end-call            W  打断、挂断
  task
    add, show                      W  添加或查看本地任务
  memory
    add, show                      W  记住或查看本地记录
  session
    resume, clear                  W  恢复上下文、清除近期对话
  calc
    compare, date, interval        W  本地比价、日期和间隔计算
```

依据包括 [旧 CLI](xianyin_cli.py)、[文件工具](desktop/file_tools.py)、[桌面分发](desktop/service.py)、[应用功能](desktop/features.py)、[窗口关闭](desktop/closing.py)、[记事本](desktop/engine.py)、[技能](desktop/learning.py)、[视频工程](desktop/shotcut.py)、[本地计算](local_calc.py)。UIA 和 OCR 是观察后端，未承诺任意应用读写。真实渲染回归独立于工程生成。

## 执行和模型边界

现有独立入口为 `python -B xianyin_cli.py --root <隔离目录>`，标准输入接收一个 JSON 请求，例如 `{"actions":[]}`。限一次性单写者目录，最多 32 个动作，按序执行，已完成动作不会自动撤销。返回 completed、error、state，须另核验业务结果。目录上限 300 项。桌面入口为同一工作树的 desktop.cmd → app.py → companion.py。不能假定旧 CLI 已与语音会话互通。

1. [Realtime](qwen_live.py) 当前为 qwen3.8-omni-flash-realtime。现有工具为 browser_open、browser_inspect、browser_follow、browser_control、xunye_read_fields、local_calc、end_call。参见[语音工具路由](voice.py)和[字段采集](app.py)。桌面转写另走助手路由。目录叶子不等于模型已注册工具。
   通话面板的「语音直连阿里云」只对千问实时语音 WebSocket 生效。默认跟随系统代理，选择后保存在本机，下次拨号生效。
2. [网页 Planner](planning_model.py) 默认 qwen-flash，可用 XIANYIN_PLANNER_MODEL 配置。桌面通话与网页规划共用百炼配置，依次读取本次手动输入、DASHSCOPE_API_KEY、本机 Voice 设置的 dashscopeConfig 文件路径。未指定时沿用程序目录的实时语音对比/.env。只读取该文件的 DASHSCOPE_API_KEY，不写回密钥。当前 JSON 输出，关闭深度思考。独立文件规划实验不改变桌面配置。
3. 按“发现 → 绑定对象 → 执行 → 回读 → 语音反馈”验收。打断后先确认已有副作用，禁止把请求已发出播报为任务完成。真实通话与脚本结果分开记录。web research query 复用普通网页搜索，不启动独立规划实验。

回归入口为 `python -B -m unittest test_xy` 和 `python -B check_xy_web.py`。后者使用离屏合成页面及模拟用户确认。

## 按应用发现本地能力

依据 DESKTOP_MODES.md 的八类应用维护场景映射。查询只读当前命令目录，列出相关本地路径和已知缺口。新增命令沿用分组前缀即可被发现，新应用和缺口仍需维护 xy_apps.py。可让规划模型先查应用、按需读帮助、再提交单步参数。未注册的动作停在缺口报告，不能执行模型生成的脚本。

```powershell
.\xy.cmd assistant apps coverage
.\xy.cmd assistant apps coverage --app "VS Code"
.\xy.cmd file settings vscode --root .\work --src settings.json --dst new.json --field editor.wordWrap --value on
.\xy.cmd file settings vlc --root .\work --src vlcrc --dst vlcrc-new --field fullscreen --value 1
.\xy.cmd media image resize --root .\work --src in.jpg --dst small.png --width 800
```

邮件备份用 file mail backup，--files 传 EML 相对路径的 JSON 数组，--dst 指定新 ZIP。最多 300 封共 64 MB。图片用已有 Pillow，输出静态 RGBA PNG，去除元数据。两种配置最多 2 MB，VLC 要求唯一对应行，VS Code 仅严格 JSON 且会重新排版。四项只核验副本，不安装应用、不写入活动配置、不验证界面。可用 python -B -m unittest test_xy_apps 复测。

## 快速查找与四类操作

窗口顶部「查找操作」或 Ctrl+Shift+K 打开本地目录。输入关键词查看参数并复制帮助命令。检索只匹配目录、路径与常用别名，不执行操作。xy search 默认显示前五项，可用 --limit 1 到 20。连续查询优先用窗口或同一进程。

在仓库根目录运行以下示例，文件名相对隔离目录 work。办公操作使用可信的小型文件，输出新副本。按页、段落及图片编号均从 1 开始。检查目标属性不保证复杂排版保真。

~~~powershell
.\xy.cmd file find --root work --query .xlsx --order size --limit 10
.\xy.cmd office sheet xlsx freeze --root work --src a.xlsx --dst b.xlsx --sheet Sheet1
.\xy.cmd office doc docx font --root work --src a.docx --dst b.docx --index 1 --font 黑体 --size 16
.\xy.cmd office ppt image align --root work --src a.pptx --dst b.pptx --slide 1 --index 1 --align center
~~~

- file find 支持本地修改日 YYYY-MM-DD、文件名子串、大小或时间降序，最多遍历 300 项。batch 只在原目录给文件加前缀。保存返回的 receipt 数组，用 file undo --root work --receipt 传回 JSON。中途失败时只记录已改名项，文件变动后停止撤回。
- XLSX 写入将普通数字解析为数值，拒绝以等号开头的内容。排序和筛选限简单表，首行为表头，列用字母。筛选隐藏未命中行，排序要求数据行无样式。Word 操作按正文段落定位，PPT 操作按单页普通图片序号定位。
- 会话内可依次发送 ["web","element","locate","--name","下载"] 和 ["desktop","guide","circle","--x","300","--y","200","--text","点这里"]，示例坐标需换成返回的全局逻辑坐标。标记十秒消失，界面移动后重新定位。
- web search results 返回当前页前 30 个符合条件的 HTTPS 候选链接，可能包含导航。web element click 仅对唯一且无遮挡的非表单 button[type=button] 弹窗确认，之后用 web page verify 或 wait 核对预期文字。wait 最多等待十秒。以上会话命令没有自动注册为实时语音工具。

## 办公文件的观察、编辑和回读

先 inspect 定位对象，再写新文件。命令行示例使用 Windows PowerShell 和单写者 work 目录。

~~~powershell
.\xy.cmd office sheet xlsx inspect --root work --src a.xlsx
.\xy.cmd office sheet xlsx range --root work --src a.xlsx --sheet Sheet1 --area A1:C4
.\xy.cmd office sheet xlsx formula --root work --src a.xlsx --dst b.xlsx --sheet Sheet1 --area D2:D4 --formula "=SUM(A2:C2)"
.\xy.cmd office doc docx spacing --root work --src a.docx --dst b.docx --index 2 --spacing 2
.\xy.cmd office ppt layout inspect --root work --src a.pptx --slide 1
.\xy.cmd office ppt layout style --root work --src a.pptx --dst b.pptx --slide 1 --shape 1 --bold yes --color 2255CC
~~~

- XLSX 区域最多 2000 格。fill 需要同形二维 JSON，接受非空文本或有限数值。formula 单独处理同表算术、SUM、AVERAGE、COUNT、MIN、MAX、ROUND、ABS，按左上格相对引用填充，使用 Windows 本机 LibreOffice 临时配置重算。重开核对公式、工作表名单和目标数值缓存，返回 values。仅处理可信副本，转换可能改变非目标格式或对象，其他 openpyxl 写入可能清空计算缓存，建议最后重算。
- DOCX 按正文段落编号处理，排除表格及页眉页脚，样式仅覆盖普通文字片段。PPTX 按页内顶层形状序号处理，不进入组合对象。reorder 的 index 是移动后的页码。页面内容变化后重新定位。二者只回读属性，不检查视觉保真。
- 当前独立评测 file_planner 仍调用旧 xianyin_cli.py。上述操作通过 xy.cmd / xy.py 访问，尚未接入实时模型工具。可运行 python -B -m unittest test_xy_layout，重算用例需要本机 LibreOffice。

## 新建办公对象

在已安装依赖的 Windows 仓库根目录使用可信小文件。以下操作只写新副本。

~~~powershell
.\xy.cmd office sheet xlsx pivot --root work --src a.xlsx --dst b.xlsx --sheet Sheet --area A1:B4 --group-by Dept --amount Cost --name Totals
.\xy.cmd office sheet xlsx chart --root work --src a.xlsx --dst chart.xlsx --sheet Sheet --area A1:B4 --cell E2 --kind line --text Costs
.\xy.cmd office sheet xlsx copy-range --root work --src a.xlsx --dst copy.xlsx --sheet Sheet --area A1:B4 --target Other --cell C1
.\xy.cmd office ppt layout textbox --root work --src a.pptx --dst b.pptx --slide 1 --x 10 --y 12 --mm 60 --height 15 --text Overview
.\xy.cmd office ppt layout notes --root work --src a.pptx --dst notes.pptx --slide 1 --text Explain
~~~

- 透视表需要 LibreOffice 自带 Python 和 UNO。源区域首行是唯一表头，按一列文本对一列数值常量求和，输出至新表。隔离配置转换整本文件，可能影响其他格式。重开检查透视对象、分组和源区域。图表首列为分类，其余列为数值，支持 line 和 column。区域复制只复制常量，不带格式，目标必须为空。
- PPT 文本框使用毫米，超出页边界拒绝。notes 追加到已有演讲者备注。DOCX table 的 --matrix 为矩形 JSON 字符串二维数组。list-items 使用 --values 字符串数组和 --kind number 或 bullet，需要模板提供对应的列表样式。两者均追加到文末。
