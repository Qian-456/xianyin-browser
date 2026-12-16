# 办公能力排查与复测

## 开工记录 · 2026-12-16

起点为 integration/executor-cli 的 2a7907b。目标是从历史办公任务中找出多次缺少的操作，补到当前 xy 并验证文件结果。沿用 desktop.cmd → app.py、xy.cmd → xy.py。evaluation/file_planner.py 启动旧 xianyin_cli.py，旧模型打分不能说明当前命令能否执行。

## 每轮复现步骤

1. 在产品仓库核对 git status -sb、git remote -v、git rev-parse HEAD 和 git ls-remote，核对启动脚本、命令目录和实际执行器。先在 ITERATIONS.md 写目标和验收条件。
2. 在原型的 osworld 目录运行 node desktop_split.cjs check。只按固定 train 的 ID 关联历史结果。把无动作、调用失败、产物不符分开，按应用统计共性。私有题面、轨迹和答案不进仓库。
3. 用 xy search、分组 list 和 --help 核对是否已有等价能力，再查 xy_local 的分发。用自建小文件跑改动前的操作，记录具体失败，优先修复能复用的缺口。
4. 从目录和分发接入。以副本为输出，检查范围、参数、目标冲突。保存后重开并回读目标属性。对照源文件、非目标区域和错误路径。
5. 冻结代码后重跑同一组合成用例，再测原有 CLI 与网页。区分结构核验、应用实机、模型和官方成绩。记录失败、限制和未测项。
6. 仅暂存本轮代码、合成测试与脱敏说明，检查差异，推送并核对远端 SHA。

## 本次实例 · 从未执行到可验收

- 先运行固定分组检查。将本地历史记录与 train 按应用和 ID 关联，只取 op 为 unsupported 的子集，Calc 34 项、Impress 28 项、Writer 16 项。对英文操作词做粗筛，Calc 含 pivot 和 chart 的各 4 项，Impress 含文本框的 3 项、备注的 2 项。词频只帮助排优先级，可能重叠或误匹配。未从原题生成测试数据。
- 基线在 2a7907b 上运行 test_xy_objects 的七个初始用例，均返回 error，目录也无对应路径。以透视表为例，普通数值填充无法生成可操作的透视对象。先用三条虚构明细、两个分组和一张需要保留的工作表建立用例。对照组故意使用已经存在的工作表名，要求拒写。
- 在 xy_catalog.py 声明参数，xy_search.py 增加中文别名，xy_local.py 分发到 xy_objects.py。复用已有区域限制和源文件检查。xy_pivot.py 在隔离的 LibreOffice 配置内用 UNO 创建透视对象，写入临时副本。项目 Python 用 openpyxl 重开，核对工作表列表、透视对象、两组金额与原区域，检查通过才发布新文件。测试独立断言另一张表仍保留原值。
- 对其余六项检查图表系列、跨表复制、文本框、备注、文末表格及列表。原七项复测均通过。追加检索、已有备注保留及路由检查。负例覆盖目标占用、文本框越界、表格不规则和额外路径注入。
- 旧批次规划脚本仍有 PPTX 编辑限制。evaluation.office_router.action_catalog('.xlsx') 可读取当前可选单文档操作。dispatch 接收 op 为 edit、command 为完整路径、args 为参数字典，绑定当前文件并指定副本。模型不能提供根目录、输入或输出路径。合成测试使用该接口生成柱状图。既有历史批次未改写，新接口还没有在线规划与官方环境成绩。

## 复测命令

在仓库根目录用 xy.cmd 所用的 Python 执行。仅使用合成素材，透视和重算用例需要本机 Windows LibreOffice。

~~~powershell
python -B -X utf8 -m unittest test_xy_objects test_xy_layout test_xy_basics test_xy test_xy_apps test_workbook test_presentation
python -B check_xy_web.py
python -B ci_core.py
~~~

目前只验证文件结构和指定内容。后续候选包括多维透视、图表样式、条件格式、组合形状、页眉页脚与多步任务的模型调度。视觉保真需要额外渲染比对。
