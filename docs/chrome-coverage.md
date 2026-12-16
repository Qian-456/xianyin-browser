# 旧版 171 条命令的回归覆盖

基线 c0c42b1。2026-12-16，独立实验工作树，未计入新增的 assistant.chrome.talk。运行 audit_xy_paths.py 以及带 --window 的第二次运行。第一组 58 项测试通过，包括本地文件、合成数据、模拟对象及拒绝用例。第二组 check_xy_web 通过，使用离屏 Qt 窗口和本地 HTML。无模型用量。

|组别|目录数|本地或模拟|离屏|分发去重|至少一次同步 ok 或 verified|
|---|---:|---:|---:|---:|---:|
|web|45|0|15|15|2|
|office|44|37|0|37|37|
|assistant.chrome|23|13|0|13|2|
|assistant|12|2|1|3|2|
|desktop|27|0|4|4|4|
|file|16|13|0|13|13|
|media|4|3|0|3|3|
|all|171|68|20|88|63|
|other|148|55|20|75|61|

assistant 不含 Chrome，other 是所有非 Chrome 命令。探针只观察 xy_local.execute 和 xy_session.dispatch 返回值，没有收集参数。异步 requested 可能在回调中验证成功，例如 check_xy_web 对搜索提取、元素操作及表单做了回读。反过来，模拟对象返回 verified 也不能证明真实应用运行过。因此最后一列不能用作产品成功率。未命中仅表示这两套测试未走到该分发路径。日常 Chrome 的既往人工验证见 [网页报告](chrome-web.md) 与 [草稿报告](chrome-draft.md)。

|命令|本地或模拟返回|离屏返回|
|---|---|---|
|assistant.apps.coverage|no_return, ok|—|
|assistant.calc.compare|—|—|
|assistant.calc.date|ok|—|
|assistant.calc.interval|—|—|
|assistant.chrome.check|verified|—|
|assistant.chrome.choose|—|—|
|assistant.chrome.compose|—|—|
|assistant.chrome.controls|blocked|—|
|assistant.chrome.current|—|—|
|assistant.chrome.drafts|—|—|
|assistant.chrome.fill|blocked|—|
|assistant.chrome.find|—|—|
|assistant.chrome.follow|blocked, requested|—|
|assistant.chrome.links|blocked|—|
|assistant.chrome.open|invalid_arguments, requested|—|
|assistant.chrome.radio|—|—|
|assistant.chrome.read|blocked, ok|—|
|assistant.chrome.reopen|blocked|—|
|assistant.chrome.save|unverified|—|
|assistant.chrome.scroll|—|—|
|assistant.chrome.search|requested|—|
|assistant.chrome.select|blocked|—|
|assistant.chrome.tabs|—|—|
|assistant.chrome.toggle|—|—|
|assistant.chrome.visit|blocked, requested|—|
|assistant.chrome.voice|—|—|
|assistant.chrome.write|blocked, local_match|—|
|assistant.memory.add|—|—|
|assistant.memory.show|—|—|
|assistant.session.clear|—|—|
|assistant.session.resume|—|—|
|assistant.task.add|—|—|
|assistant.task.show|—|—|
|assistant.voice.end-call|—|—|
|assistant.voice.interrupt|—|requested|
|desktop.app.close|—|—|
|desktop.app.interfaces|—|—|
|desktop.app.launch|—|—|
|desktop.app.open-file|—|—|
|desktop.app.switch|—|—|
|desktop.app.version|—|—|
|desktop.cost|—|—|
|desktop.feature.enumerate|—|—|
|desktop.feature.locate|—|—|
|desktop.feature.open|—|—|
|desktop.guide.arrow|—|ok|
|desktop.guide.circle|—|ok|
|desktop.guide.clear|—|ok|
|desktop.guide.highlight|—|ok|
|desktop.notepad.background-copy|—|—|
|desktop.notepad.inspect|—|—|
|desktop.notepad.quick-input|—|—|
|desktop.notepad.replace-line|—|—|
|desktop.skill.clear|—|—|
|desktop.skill.show|—|—|
|desktop.window.bind|—|—|
|desktop.window.controls|—|—|
|desktop.window.enumerate|—|—|
|desktop.window.maximize|—|—|
|desktop.window.minimize|—|—|
|desktop.window.preview|—|—|
|desktop.window.restore|—|—|
|file.batch|no_return, verified|—|
|file.copy|no_return, verified|—|
|file.find|ok|—|
|file.inspect|—|—|
|file.mail.backup|no_return, verified|—|
|file.mkdir|verified|—|
|file.move|verified|—|
|file.notes|—|—|
|file.open|—|—|
|file.rename|no_return, verified|—|
|file.settings.vlc|no_return, verified|—|
|file.settings.vscode|no_return, verified|—|
|file.undo|no_return, verified|—|
|file.write-text|no_return, verified|—|
|file.zip.inspect|ok|—|
|file.zip.pack|verified|—|
|media.image.resize|no_return, verified|—|
|media.inspect|—|—|
|media.shotcut.build|verified|—|
|media.shotcut.inspect|ok|—|
|office.doc.docx.font|verified|—|
|office.doc.docx.heading|no_return, verified|—|
|office.doc.docx.inspect|ok|—|
|office.doc.docx.paragraph|verified|—|
|office.doc.docx.spacing|no_return, verified|—|
|office.doc.docx.style|verified|—|
|office.doc.odt.read|ok|—|
|office.doc.odt.replace|verified|—|
|office.doc.wps.append|—|—|
|office.doc.wps.launch|—|—|
|office.doc.wps.new|—|—|
|office.doc.wps.save|—|—|
|office.doc.wps.write|—|—|
|office.export.docx|verified|—|
|office.export.pdf|verified|—|
|office.export.xlsx|verified|—|
|office.ppt.edit.content|verified|—|
|office.ppt.edit.table-row|no_return, verified|—|
|office.ppt.edit.title|no_return, verified|—|
|office.ppt.image.align|verified|—|
|office.ppt.image.insert|verified|—|
|office.ppt.image.move|no_return, verified|—|
|office.ppt.image.resize|verified|—|
|office.ppt.layout.background|verified|—|
|office.ppt.layout.inspect|ok|—|
|office.ppt.layout.reorder|verified|—|
|office.ppt.layout.style|no_return, verified|—|
|office.ppt.text.read|ok|—|
|office.ppt.text.replace|verified|—|
|office.sheet.ods.read|ok|—|
|office.sheet.ods.replace|verified|—|
|office.sheet.report.from-csv|verified|—|
|office.sheet.xlsx.fill|no_return, verified|—|
|office.sheet.xlsx.filter|verified|—|
|office.sheet.xlsx.formula|no_return, verified|—|
|office.sheet.xlsx.freeze|verified|—|
|office.sheet.xlsx.inspect|ok|—|
|office.sheet.xlsx.range|no_return, ok|—|
|office.sheet.xlsx.read|ok|—|
|office.sheet.xlsx.sort|no_return, verified|—|
|office.sheet.xlsx.style|verified|—|
|office.sheet.xlsx.write|no_return, verified|—|
|office.suite.libreoffice|—|—|
|office.suite.wps|—|—|
|web.collect.copy|—|—|
|web.collect.download|—|—|
|web.collect.forget|—|—|
|web.collect.pick|—|—|
|web.collect.report|—|—|
|web.collect.save-rule|—|—|
|web.collect.scan|—|—|
|web.collect.translate-paper|—|—|
|web.collect.verify|—|—|
|web.demo.manual|—|—|
|web.demo.play|—|—|
|web.demo.stop|—|—|
|web.element.click|—|requested|
|web.element.locate|—|requested|
|web.form.batch|—|requested|
|web.form.candidate|—|—|
|web.form.date|—|—|
|web.form.fill|—|requested|
|web.form.filter|—|—|
|web.form.filters|—|requested|
|web.form.inspect|—|—|
|web.form.select|—|requested|
|web.form.verify|—|requested|
|web.link.enumerate|—|requested|
|web.link.follow|—|—|
|web.page.bookmark|—|—|
|web.page.export-pdf|—|—|
|web.page.extract|—|requested|
|web.page.find|—|—|
|web.page.handoff|—|—|
|web.page.inspect|—|—|
|web.page.open|—|—|
|web.page.query|—|—|
|web.page.read|—|—|
|web.page.scroll|—|—|
|web.page.verify|—|requested|
|web.page.wait|—|requested|
|web.research.cancel|—|—|
|web.research.query|—|—|
|web.research.resume|—|—|
|web.search.results|—|requested|
|web.tab.close|—|no_return, ok|
|web.tab.new|—|blocked|
|web.tab.restore|—|—|
|web.tab.switch|—|ok|
