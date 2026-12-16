# 三套办公软件共用的 CLI

Windows 上操作可信的本地 XLSX、PPTX 副本。先运行 `.\xy.cmd office sheet native list` 或 `.\xy.cmd office ppt native list`，在具体命令后加 `--help`。需要安装项目依赖。明确指定后端，操作失败不会换另一家重试。

| --backend | 接口 | 要求 |
|---|---|---|
| microsoft | Excel.Application、PowerPoint.Application | 可正常启动且已激活的 Windows 桌面 Office，pywin32 |
| wps | ket.Application、kwpp.Application | WPS 表格和演示的 COM 组件，pywin32 |
| libreoffice | Calc / Impress UNO | Program Files 下的 LibreOffice，含 program/python.exe 与 soffice.com。每次使用独立临时配置和随机本机管道。 |

所有操作都需要 `--root` 和 `--src`。文件名相对于单写者工作目录。读操作只开临时副本，写操作另需未占用的 `--dst`，源和目标的扩展名应相同。仅访问指定软件打开的副本，不使用 ActiveWorkbook、ActivePresentation 或当前选择。COM 服务可能自行显示窗口。不要传入带宏、外链、嵌入对象、密码、签名或来源不明的文件。包检查只做有限筛选，无法替代系统隔离。

## 表格

```powershell
$common = @('--backend','microsoft','--root','.\work','--src','data.xlsx')
.\xy.cmd office sheet native read @common --range A1:B4
.\xy.cmd office sheet native formula @common --range B5 --formula '=SUM(B2:B4)' --dst total.xlsx
.\xy.cmd office sheet native sort @common --range A2:B4 --column 2 --order desc --dst sorted.xlsx
.\xy.cmd office sheet native style @common --range A1:B1 --bold yes --size 18 --align center --dst header.xlsx
```

需要不同软件时换掉 backend 的值。每次从 src 开始，后续步骤要接着编辑请明确传入上一步的 dst。工作表用 `--sheet` 指定，默认第 1 张，仅支持普通工作表。区域为单格或 A1 矩形，最多 10000 格。

- read 读取值。write 接收 `--values` 二维 JSON 数组，大小必须匹配，例 `[[1,2],[3,4]]`。文本不能以公式触发符开头。Windows 终端传复杂字符串有引号差异，也可使用 xy session 的 JSON 字符串数组输入。
- formula 支持同表连续数值区域上的 SUM、AVERAGE、MAX、MIN、COUNT，检查公式和重算缓存。sort 面向不含标题的简单数值列，列号相对于区域，从 1 开始。不要混入合并格、跨表公式或混合类型。
- style 同时设置粗体、字号、水平对齐。format 支持 0、0.00、0%、0.00%、#,##0.00。clear 清除内容。rename 更改表名。

## 演示

```powershell
$common = @('--backend','wps','--root','.\work','--src','deck.pptx')
.\xy.cmd office ppt native read @common --slide 1
.\xy.cmd office ppt native text @common --shape Headline --text 季度销售 --dst title.pptx
.\xy.cmd office ppt native table-cell @common --shape Metrics --row 2 --column 2 --text 42 --dst table.pptx
.\xy.cmd office ppt native notes @common --text 会议备注 --dst notes.pptx
```

页号、行号、列号从 1 开始，默认第 1 页。用同一后端 read 返回的唯一名称指定顶层对象。text 替换整个文本框，style 设置整框文字，move 按磅设置左上角坐标。table-cell 改单元格，notes 替换备注正文。add-slide 在末尾加一页并写入文本框。只支持单行文本。原来的简版 text 与文件级 edit 路径保留。

## 状态与复现

操作进入 [原生分发与核验器](desktop/office_native.py)，由 [独立工作进程](desktop/office_worker.py) 连接应用。ok 表示读操作返回数据，verified 表示保存并独立回读指定属性后交付。失败、超时、未核实不可当作完成。工作进程限时 45 秒，超时可能留下软件窗口，先核对再重试。不会主动退出已有的 Office 或 WPS 应用。结果仅核对列明的目标，不保证跨套件排版、动画、隐藏内容等全部无损。

本机合成复测用项目 Python 执行 `python -B trial_native.py`。仅测试额外需要 [XlsxWriter](https://github.com/jmcnamara/XlsxWriter) 生成输入，见 requirements-native-test.txt。试验会实际调用三套应用，在临时目录执行，输出每次的 JSON 记录。不要提交含环境信息的错误原文。单元回归用 `python -B -m unittest test_office_native`。本功能未自动注册为 Realtime 工具，不需要通话或模型密钥。

[本机实测报告与限制](OFFICE_RESULTS.md)

## 显示副本

原生命令支持 --visible yes，默认 no。操作期间请求显示临时文件，结束后自动关闭副本。可见模式可能切换前台，WPS 表格优先连接可用实例。请勿同时编辑临时副本。仍按文件路径绑定文档，不发送全局按键。返回的 window_shown 表示是否观测到非最小化的 COM 文档窗口或 UNO 报告容器可见，未请求时为空。窗口可能被遮挡，无法确认显示时仍按文件回读独立判断交付结果。

运行 python trial_native.py write add-slide 可复现分段计时，加 --visible 可检查可见模式。open_ms 包括请求显示时的窗口等待，edit_ms 仅统计文档操作，save_close_ms 包括保存和关闭。ms 还包含工作进程和交付核验等开销。

## 复用已打开的文档

运行 `xy.cmd office session --root D:\Work --backend wps`，按行输入 UTF-8 JSON。Microsoft 使用 microsoft。LibreOffice 需要已启用的本机 UNO 管道，使用 libreoffice 并加 --pipe 管道名。不会启动另一套应用代替连接。只在信任的专用目录使用，目录中的已打开工作簿与演示均在授权范围内。

启动时列出本次发现的文档，每种文档只有一个候选时自动选中。多份同类文档用 use 选一次，编号仅在本次连接内有效。切换焦点不会切换目标。连接期间新开的文件需要重新连接才能发现。应用未公开接口的实例可能不在清单内。先看清单核对目标。

```json
{"op":"list"}
{"op":"use","id":"1"}
{"op":"write","range":"B2","values":[[35]]}
{"op":"read","family":"sheet","range":"B2"}
{"op":"text","shape":"Headline","text":"季度简报"}
{"op":"exit"}
```

修改直接作用于所选文件的内存内容。应用本身可能自动保存或触发事件。无自动撤销。弦音不主动保存、不关文档，退出只释放连接。仅支持已落盘的本地 XLSX 和 PPTX。默认第一个工作表或第一张幻灯片，按需传 sheet 或 slide。其他参数与 native 对应命令相同，去掉 root、backend、src、dst、visible。read 和 style 有歧义时需写 family。write、text 的 verified 表示应用内回读一致，不代表磁盘保存。其他修改返回 requested。写入异常先核对现状，不自动重试。ms 不含初次连接。会话与语音桌面仍分离。

会话修改默认尝试定位目标区域或幻灯片，并请求最大化编辑窗口。located 表示定位调用正常返回，foreground 表示在检查时为系统前台，maximized 表示窗口已最大化。窗口被遮挡、系统拒绝切换焦点或找不到唯一匹配窗口时，不保证用户看见。不会因展示失败重做写入。旧副本路径加 --visible yes 也会请求最大化，完成即关闭副本。
