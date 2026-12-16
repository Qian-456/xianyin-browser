# 日常 Chrome 通用网页实测

2026-12-16，北京时间 19:14–19:24，实验分支 experiment/streaming-tool-dispatch，基线 d3ba748。通过 xy.cmd / xy.request → xy_local → xy_tabs 和 xy_chrome_web，驱动本机已安装的 Chrome。单独创建窗口，核对七个测试标签后关闭，原三个窗口保留。沿用已有公开地址检查，抽到 public_target.py 供两种浏览器入口共用。不启用远程调试，不读浏览器配置或 Cookie。

## 实测

|任务|观察结果|
|---|---|
|当前页与标签切换|读到示例页，成功切换到 Python 教程、必应结果、Selenium 演示页，过期标题被拒绝|
|正文和筛选|Python 教程读回匹配小节，错误主机被拦截|
|上下滚动|教程目录 0% → 23.09% → 0%，均核对垂直滚动百分比|
|打开网页|visit 请求后核验 Selenium Web form 标题及地址|
|搜索与结果导航|search 请求后核验必应结果，links 找到 Python 官方教程入口，follow 按唯一名称和网址打开，核对 docs.python.org 标题和小节。替换过的目标网址被拒绝|
|页内查找|两段标题定位后 in_view 均为真，后一个命中超过 11000 字，滚动约 66.95%。缺失关键词返回 not_found|
|表单|公开演示页的中文文本框、复选框、单选项、下拉 Two 均写入并读回。重复勾选未反转，非空文本框拒绝覆盖，未点击提交|

## 失败、修复与限制

- 最初窗口最小化时读到了旧状态。模拟防覆盖的第二次请求替换了第一次的测试文字，复选框也出现误反转。仅发生在合成演示字段。现已拦截最小化窗口，检查 URL、文档与字段身份，单次派发，多次只读核对。恢复窗口后在新标签按原场景复测，四项写入均成功，非空拒写且重复勾选无变化。随后 check_chrome_web.py 复测时最小化拦截生效，恢复后 10 项通过。页面脚本仍可能在观察期后异步改值。
- 直接给下拉框设置文本未生效。改为展开后选择唯一可用选项并读回。自定义控件和未暴露辅助信息的页面不保证支持。
- Chrome 长页面的 FindText 曾在“匹配”后返回错误区段，视口留在顶部。改用正文命中加文本节点定位，单独回报是否可见。跨节点命中可能只有文本结果。
- 必应两次同关键词返回的链接标题不同，初次精确过滤为空。重新列出当次候选后使用实际标题和地址。导航仅核对运行时匹配的公开链接，不能保证后续站点重定向结果。没有测试支付、登录、文件上传、对外提交或任意按钮点击。

## 可重复检查

在独立 Chrome 窗口打开 [Selenium 演示表单](https://www.selenium.dev/selenium/web/web-form.html)，保持窗口非最小化，用 xy.cmd assistant chrome tabs 找到该窗口编号，运行 `python check_chrome_web.py --window 1234 --demo-form`（替换编号）。仅使用演示表单，写入测试数据后留在原页，不提交。

离线 unittest 共 49 项通过，覆盖 test_chrome_web、test_xy_tabs、test_chrome_cli、test_xy、test_gmail_timing、test_voice_config。另有 test_search_evidence.py、test_voice_sources.py 和内嵌窗口 check_xy_web.py 通过。内嵌回归与 Chrome 实测分开。此次是自建 CLI 功能验证，没有模型、语音、官方题库或 API 费用。未测通用网页语音端到端。
