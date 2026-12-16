# 从技能和修改结果发现操作

独立实验，工作树根目录用项目 Python 运行。仅处理获准的本地源码和自建严格 JSON 副本。没有自动注册、持久化或联网。

~~~powershell
python -B -m evaluation.feedback_cli scan path/to/script.py
python -B -m evaluation.feedback_cli compare before.json after.json
python -B -m unittest test_feedback_cli test_xy_apps test_desktop_learning
~~~

- scan 静态读取 Python argparse 的直接赋值、字面子命令和参数名。空键代表根参数。不会导入目标脚本。扫描输出只当提示，别直接执行。动态注册、约束、必填关系和副作用需另看帮助及源码。
- 参考 [剪映技能](https://github.com/isYangs/jianying-editor-skill) 本地 VERSION 1.5.0 的草稿检查工具。静态发现 list、show、summary。另在临时目录对一条视频轨的两份合成内容调用 summary，片段数分别为 1、2。只验证计数，无法从计数分辨切分还是插入。未读取实际草稿。
- compare 将前后两个 JSON 对象的唯一顶层变化映射到已知 file settings vscode，先查帮助，再在临时副本实际运行。只有完整 JSON 类型和值匹配才输出模板。保留字段名，文件路径与值换成占位符。没有变化、多字段、删除、重复键、未知选项、类型不符都不产生模板。仅比较解析后的 JSON，未验证注释、排版或应用生效。
- 参照 [CLI-Anything refine](https://github.com/HKUDS/CLI-Anything/blob/main/cli-anything-plugin/commands/refine.md) 的差距分析流程。新动作仍需根据公开源码和接口开发适配并测试。未执行上游插件或复制其代码。弦音 desktop/learning.py 仍只复用已有观察和换行动作模板。实验结果不写入技能库。
