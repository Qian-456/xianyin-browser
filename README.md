# 弦音 · Xianyin Browser

Windows 浏览器助手原型。以页面文字、链接和表单状态驱动操作，支持千问实时语音、只读公开资料调研和本地计算。

## 启动

在 Windows 上安装 Python 3.12 和 Edge，在 PowerShell 中运行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

千问语音在通话面板输入百炼密钥，默认地域可留空工作空间。公开调研可读取环境变量 `DASHSCOPE_API_KEY`，勾选「AI 调研」后启用。另一个可选语音入口依赖独立安装的 Brah 和本地桥接，本仓库未附带该运行环境。

## 数据与限制

使用云端模型会产生费用。通话会发送音频，调研会发送问题、页面摘录和链接。请只在公开资料中使用，遇到登录、验证或受限页面由用户处理。可取消任务。页面操作可能改变网站状态，建议用测试账号和模拟表单验证。

## 回归检查

运行 `python execution_test.py` 和 `python test_replanner.py`，后者使用本地测试页面和模拟规划结果。仓库不包含评测题库、用户配置、浏览历史和运行日志。评测脚本的通过率不能代表桌面语音端的成功率。
