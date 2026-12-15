# 第一次贡献弦音

先选一个你能判断对错的动作。目标是让用户说清楚步骤后，助手尽快开始正确操作，并能在用户改口时停下。

## 三分钟跑一次离线检查

在集成分支 `integration/executor-cli` 的仓库根目录，用 Python 3.12 运行以下命令。Linux 也可以使用 python3。

```shell
python ci_core.py
```

它用标准库检查许可声明、CLI 目录、合成文件、表格和本地技能。无需 API Key、真实账户或 Office。若你只添加了一个测试，先单独跑它，再跑对应的一组回归。

## 选一个有明确终点的小任务

先搜索已有 Issue。想认领就留言说准备改哪个文件、怎样验证；没有对应 Issue 时使用“认领一个操作”模板。下表是候选任务，尚未分配编号。

| 适合谁 | 从哪个文件开始 | 完成条件 |
| --- | --- | --- |
| 第一次写测试 | [test_workbook.py](test_workbook.py) | 合成表格加入小数、负数和空白行，分别核对明细行数与总额，说明哪些输入应被拒绝 |
| Linux / CI | [ci_core.py](ci_core.py) | 为带中文与空格的隔离目录补一个跨平台复制回读测试，两个系统都验证原文件不变 |
| 前端 | [check_xy_web.py](check_xy_web.py) | 选中一项后页面重排，第二步仍按标签定位，重名时停下；用新 DOM 回读结果 |
| 实时音频 | [test_voice_sources.py](test_voice_sources.py) | 注入“旧请求、语音打断、新请求、旧回复”事件，断言旧回复不能启动下一步或覆盖新状态 |
| Windows 自动化 | [test_features.py](test_features.py) | 模拟两个同名窗口，证明目标不唯一时不会产生输入，用户明确选择后只作用于目标 |
| 性能测量 | [bench_first_tool.py](bench_first_tool.py) | 提交离线合成时间线，区分模型决策、界面可见和最终回读；缺少时间点的样本单列，不计为零毫秒 |

不会写代码也可以贡献。用自建页面或空白文档复现问题，写下系统和应用版本、你说的步骤、预期与实际变化、在哪一步打断。无需上传录音、真实文件或账号页面。

## CI 分工

[GitHub Actions](.github/workflows/offline.yml) 在拉取请求和指定分支推送时运行。Linux 负责可移植逻辑；Windows 也跑同一套检查，并增加以下依赖和测试。

```powershell
python -m pip install --only-binary=:all: PySide6==6.12.1
python -X utf8 -m unittest -v test_features
python -X utf8 test_voice_sources.py
```

涉及网页会话的修改还请在装好项目依赖的 Windows 上运行 `python check_xy_web.py`。它使用本地合成页面。真实麦克风、计费模型、WPS 和有焦点的桌面测试单独记录，不在外部 PR 上运行。请勿把题库、参考答案、模型密钥或原始回放提交到仓库。

## 提交一个可复查的 PR

以 `integration/executor-cli` 为目标分支，一次解决一个问题。新增工具先在 [xy_catalog.py](xy_catalog.py) 描述参数、依赖、范围和核验，再接入 [本地](xy_local.py) 或 [会话](xy_session.py) 分发，同步 [目录](CLI_CATALOG.md)。核验失败要能停下，不能因为超时而重复写入。

列出运行过的命令、未测环境和已知失败。性能改动用同任务、同入口、同设备，分别报告冷启动和常驻会话、成功数、耗时中位数与慢请求、模型调用次数和费用。仅有 CLI 结果时不要声称语音端到端已通过。
