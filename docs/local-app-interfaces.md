# 八类应用的本地接口勘察

2026-12-16。仅探索。没有安装第三方工具或读取用户配置。引用上游资料，未复制上游实现。

## 可复用的补全流程

[CLI-Anything](https://github.com/HKUDS/CLI-Anything#readme) 的 refine 能围绕已有命令工具找缺口、补实现、测试和文档。适用于开发阶段。弦音当前的 coverage 是人工维护的场景映射，不能自行判断任意软件功能。建议以一项缺口为单位，让开发模型查看上游公开接口和本地帮助，生成小范围适配和合成测试。在新副本上验证目标和非目标内容，复测失败分支，经审查后才进 xy 目录。语音运行时只传已注册的参数。模型不接触邮件、个人配置或评测题。尚未运行 refine 或验证它能直接更新弦音代码。

## 本机实测

在仓库根目录运行下列 Windows 独立实验。需要带 Python 和 UNO 的 LibreOffice。本机 26.8.3.1 自带 Python 3.13.18，项目 Python 无 uno。使用临时配置和随机命名管道，逐项新建、保存、关闭、重开检查，退出后删除临时样例。未在现有会话操作。

~~~powershell
& 'C:/Program Files/LibreOffice/program/python.exe' -B evaluation/probe_office_uno.py
~~~

| 场景 | 两轮均通过 | 待补验收 |
|---|---|---|
| Calc | A3 的 SUM 公式、结果 42、背景色 | 修改已有副本后重算和其他工作表保真 |
| Writer | 第一段 18 磅加粗，第二段文本保留且未加粗 | 多处匹配、嵌套样式和分页 |
| Impress | 两个同文矩形以名称区分，右侧移动，重开核对两者横坐标 | 组合形状、重名冲突、视觉排版 |

优先用 [LibreOffice](https://github.com/LibreOffice/core) 的 UNO。现有 desktop/direct.py 侧重格式转换。可参考 [OOO Development Tools](https://github.com/Amourspirit/python_ooo_dev_tools)；本次未依赖该封装。[CLI-Anything 办公工具](https://github.com/HKUDS/CLI-Anything/blob/main/skills/cli-anything-libreoffice/SKILL.md) 提供导入入口，复杂文件往返保真尚未验证。生产接入前需限定工作目录、禁用宏和外部更新，处理超时与未核验写入。合成实验没有用户文件输入。

## 其余五类

| 场景 | 推荐入口 | 限制 |
|---|---|---|
| GIMP | [Pillow](https://github.com/python-pillow/Pillow) 裁剪和模糊已在内存合成图检查输出尺寸。[CLI-Anything 的实现说明](https://github.com/HKUDS/CLI-Anything/blob/main/gimp/agent-harness/GIMP.md) 区分图层合成和 XCF | 未验证滤镜像素或原工程。XCF 需另测 [GIMP 批处理](https://developer.gimp.org/api/3.0/libgimp/class.BatchProcedure.html) |
| VS Code | [jsonc-parser](https://github.com/microsoft/node-jsonc-parser) 局部修改带注释设置；[扩展 API](https://code.visualstudio.com/api/references/vscode-api) 获取编辑器选区、应用工作区编辑 | 当前 Node 未解析到该包。扩展要在编辑器宿主加载 |
| Thunderbird | [官方扩展示例](https://github.com/thunderbird/webext-examples) 配合 [消息 API](https://webextension-api.thunderbird.net/en/daily-mv3/guides/manifestV3.html) 读取原始邮件、移动、标签 | 需核对实际版本和权限。先用测试邮箱。未连接账号 |
| VLC | [python-vlc](https://github.com/oaubert/python-vlc) 的 [播放器接口](https://python-vlc.readthedocs.io/en/latest/api/vlc/MediaPlayer.html) 暂停、定位、字幕轨 | 需绑定和 libVLC。自建播放器不能证明接管已打开的窗口 |
| Windows | 现有 [pywinauto](https://github.com/pywinauto/pywinauto) 按控件定位、读写、再读取 | 仅确认包可加载条件，未测应用控件。自绘界面需单独验证 |
