"""Explicit, process-local session. No socket, remote service or arbitrary shell."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Thread

from PySide6.QtCore import QObject, Signal, QTimer, Slot, Qt
from PySide6.QtWidgets import QApplication

from xy import emit, request


class Terminal(QObject):
    line = Signal(str)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.line.connect(self.accept, Qt.QueuedConnection)
        self.number = 0
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.running = None

    def submit(self, execute, key, values, reply):
        if self.running and not self.running.done():
            return dict(status='blocked',reason='local_busy')
        def job():
            try:
                result = execute(key,values)
            except Exception as exc:
                result = dict(status='error',error=type(exc).__name__,detail=str(exc)[:400])
            reply(result)
        self.running = self.pool.submit(job)

    def read(self):
        for line in sys.stdin:
            self.line.emit(line)

    @Slot(str)
    def accept(self, line):
        self.number += 1
        n = self.number
        def reply(data):
            emit(dict(id=n, **data))
        try:
            argv = json.loads(line)
        except ValueError:
            return reply(dict(status='error', detail='每行一个 JSON 字符串数组'))
        result = request(argv, self.window, reply, self.submit)
        if result is not None:
            reply(result)


def start():
    from app import Browser
    app = QApplication(sys.argv[:1])
    app.setApplicationName('BrowserAssistantOrb')
    w = Browser()
    w.show()
    app.aboutToQuit.connect(w.shutdown)
    terminal = Terminal(w)
    emit(dict(status='ready', usage='每行一个 JSON 字符串数组，例如 ["web","list"]。关闭窗口退出。'))
    Thread(target=terminal.read, daemon=True).start()
    try:
        app.exec()
    finally:
        terminal.pool.shutdown(wait=True)


def choice(value, mapping):
    if value not in mapping:
        raise ValueError('可选值 '+', '.join(mapping))
    return mapping[value]


def desktop(key, p):
    from desktop.features import parse, app_name
    from desktop.wps_intent import Plan, parse as writer
    leaf = key.split('.')[-1]
    name = p.get('app')
    if name and not app_name(name):
        raise ValueError('无法识别的应用')
    if key.startswith('office.doc.wps.'):
        if leaf == 'launch':
            return Plan(launch=True)
        if leaf == 'new':
            return Plan(create=True)
        if leaf == 'save':
            plan = writer('保存到桌面，命名为'+p['name'], True)
            if not plan or not plan.save or plan.save != p['name']:
                raise ValueError('需要简单文件名，不带扩展名')
            return Plan(save=plan.save)
        text = p['text']
        if not text.strip() or len(text)>32000 or any(ord(c)<32 and c not in '\t\r\n' for c in text):
            raise ValueError('正文无效')
        return Plan(text=text, append=leaf=='append')
    if key.startswith('office.suite.'):
        name = 'WPS' if leaf=='wps' else 'LibreOffice'
        component = choice(p['component'],{s:s for s in ('表格','文字','演示')})
        if name == 'WPS' and component=='文字':
            return Plan(launch=True)
        return parse('打开'+name+component)
    if leaf in ('open','locate') and name:
        req = parse(('打开' if leaf=='open' else '找到')+name+'的'+p['feature'])
        allowed = ('打开','组件') if leaf=='open' else ('找到',)
        if not req or req.app!=app_name(name) or req.action not in allowed:
            raise ValueError('不支持的功能')
        return req
    if name:
        template = choice(leaf,dict(version='查看{}版本',interfaces='查看{}接口',launch='打开 {}',
            switch='切换到{}',close='关闭{}',enumerate='列出{}功能',minimize='最小化{}',
            maximize='最大化{}',restore='还原{}',**{'open-file':'用{}打开文件'}))
        text = template.format(name)
        return text if leaf=='launch' else parse(text)
    if key.startswith('desktop.notepad.') and leaf in ('inspect','replace-line'):
        mode = choice(p.get('mode','混合'),{v:v for v in ('混合','视觉','学习')})
        action = '读取' if leaf=='inspect' else f"替换第{p['line']}行为{p['text']}"
        from desktop.service import parse as parse_note
        if not parse_note(mode+action):
            raise ValueError('行号或内容无效')
        return mode+action
    return choice(leaf,{'open':'打开 {name}', 'enumerate':'窗口','bind':'绑定 {index}',
        'preview':'预览','controls':'控件','quick-input':'快速输入第{line}行',
        'background-copy':'后台 导出副本','show':'技能','clear':'清除技能','cost':'成本'}).format(**p)


def dispatch(w, key, p, reply):
    a, pages = w.assistant, w.pages
    leaf = key.split('.')[-1]
    requested = dict(status='requested', detail='已交给窗口，等待回读或确认')
    if key in ('assistant.voice.interrupt','web.research.cancel','web.demo.stop'):
        if key == 'assistant.voice.interrupt':
            a.interrupt()
        elif key == 'web.research.cancel':
            w.replan.cancel()
        else:
            a.player.stop()
            a.manual.cancel()
        return requested
    if key == 'assistant.voice.end-call':
        if a.v.q.ws is not None:
            a.v.q.close()
        elif a.v.active:
            a.v.voice.send(dict(command='hangup'))
        return requested
    if key == 'desktop.guide.clear':
        from xy_guide import show
        return show(w,leaf,p)
    if (a.desktop.busy or w.busy or a.v.voice.request or a.manual.busy or a.player.active
            or getattr(w,'cli_pending',None) or a.pending is not None):
        return dict(status='blocked', reason='busy')
    if w.replan.held and key.startswith('web.') and key != 'web.research.resume':
        return dict(status='blocked',reason='waiting_for_user')
    if any(not str(v).strip() for v in p.values()):
        raise ValueError('参数不能为空')
    if key.startswith('desktop.guide.'):
        from xy_guide import show
        return show(w,leaf,p)
    if key.startswith(('desktop.','office.')) or key=='file.open':
        cmd = desktop(key, p)
        if cmd is None:
            raise ValueError('不支持的应用操作')
        a.desktop.command(cmd)
        return requested
    if key.startswith('assistant.'):
        if key=='assistant.session.clear':
            a.erase()
        elif key=='assistant.session.resume':
            a.run('继续上次任务')
        else:
            page = a.tasks if '.task.' in key else a.memory
            if leaf=='show':
                return dict(status='ok',data=page.values())
            page.add(p['text'])
        return requested
    if key.startswith('web.tab.'):
        if leaf in ('switch','close'):
            i = p['index']-1
            if not 0<=i<pages.strip.count():
                raise ValueError('标签页序号越界')
            if leaf=='switch':
                pages.strip.setCurrentIndex(i)
            else:
                pages.close(i)
        elif leaf=='new':
            pages.add()
        elif not pages.restore():
            return dict(status='blocked',reason='没有可恢复的页面')
        return dict(status='ok', count=pages.strip.count(), current=pages.strip.currentIndex()+1)
    if key in ('web.page.open','web.page.query','web.research.query'):
        from web_actions import target
        from navigation import safe
        if leaf=='open' and not p['url'].startswith('https://'):
            raise ValueError('需要 HTTPS 地址')
        raw = p['url'] if leaf=='open' else '搜索 '+p['query']
        url = target(raw,a.demo)
        if not url or (url!=a.demo and not safe(url)):
            raise ValueError('无效或受限网址')
        w.replan.reset_page()
        a.nav_pending=True
        w.web.setUrl(url)
        return requested
    if key=='web.research.resume':
        w.replan.resume()
        return requested
    if key.startswith('web.collect.') or key=='web.page.read':
        if leaf=='download':
            from fetch_public import resolve
            if not resolve('下载 '+p['source']):
                raise ValueError('不支持的下载来源')
            a.download('下载 '+p['source'])
        elif leaf in ('report','translate-paper','read'):
            a.run({'report':'生成报告','translate-paper':'翻译论文','read':'读取本页'}[leaf])
        else:
            choice(leaf,{'pick':w.start_pick,'save-rule':w.save,'forget':w.forget,
                         'scan':w.scan,'verify':w.scan,'copy':w.copy})()
        return requested
    if key.startswith('web.demo.'):
        outcome = a.manual.handle(p['command'],'text') if leaf=='manual' else a.player.command(p['command'])
        return dict(status='requested' if outcome else 'blocked', detail=outcome)
    if key=='web.page.export-pdf':
        pages.pdf()
        return requested
    return browser(w, key, p, reply)


def browser(w, key, p, reply):
    import form_controls as fc
    import navigation
    leaf = key.split('.')[-1]
    gen, view = w.gen, w.web
    token = object()
    w.cli_pending = token

    def valid():
        return w.cli_pending is token and gen==w.gen and view is w.web

    def finish(message):
        if w.cli_pending is not token:
            return
        status = 'observed'
        if not valid():
            status, message = 'unverified', '页面已变化'
        elif key != 'web.page.extract' and str(message).startswith('已核对'):
            status = 'verified'
        elif key.startswith('web.form.') and leaf not in ('inspect','filters'):
            status = 'unverified'
        w.cli_cancel = w.cli_pending = None
        reply(dict(status=status, data=message))

    def expire(reason='等待超时，先核对当前状态'):
        if getattr(w, 'cli_pending', None) is token:
            w.cli_cancel = w.cli_pending = None
            reply(dict(status='unverified', detail=reason))

    w.cli_cancel = lambda: expire('已打断，请核对已发生的变化')
    QTimer.singleShot(30000,expire)
    try:
        if key in ('web.search.results','web.element.locate','web.element.click','web.page.extract','web.page.wait','web.page.verify'):
            from xy_web import action
            action(w,view,leaf,p,valid,finish,expire)
        elif key.startswith('web.guide.'):
            import page_guide
            page_guide.run(w,leaf,p.get('target',''),finish,owner='cli')
            return dict(status='requested')
        elif key=='web.page.inspect':
            navigation.observe(w,finish)
        elif key=='web.link.follow':
            def follow(url):
                if valid():
                    w.web.setUrl(url)
                finish('已请求导航，请复查页面')
            navigation.follow(w,p['name'],follow,finish)
        elif key.startswith('web.form.') and leaf!='inspect':
            if 'fields' in p:
                fields = json.loads(p['fields'])
                if not isinstance(fields,dict) or not fields or any(not isinstance(v,str) for v in fields.values()):
                    raise ValueError('需要字段名到字符串的对象')
                rows = fc.parse('批量填写 '+ '，'.join(k+'='+v for k,v in fields.items()))
                if not rows or [r['name'] for r in rows]!=list(fields) or any(
                        r['value']!=fc.date_value(fields[r['name']].strip()) for r in rows):
                    raise ValueError('字段数量、名称或分隔符无效')
                if leaf=='verify':
                    fc.verify_later(w,rows,finish,valid,gen)
                else:
                    fc.batch(w,rows,finish,valid)
            else:
                cmd = choice(leaf,dict(fill='填写 {field}={value}',select='选择 {field}={value}',
                    filters='列出筛选项',candidate='点选候选 {name}',date='点选日期 {date}'))
                if any(c in p.get('field','') for c in '=＝') or not fc.control(w,cmd.format(**p),finish,valid):
                    raise ValueError('表单参数无效')
        else:
            if leaf=='scroll':
                cmd = choice(p['direction'],dict(up='向上翻页',down='向下翻页'))
            elif leaf=='handoff':
                cmd = choice(p['browser'],{'Chrome':'用Chrome打开本页','Edge':'用Edge打开本页'})
            else:
                cmd = choice(leaf,dict(find='页内查找 {text}',bookmark='收藏本页',
                                       enumerate='列出链接',inspect='查看网页控件')).format(**p)
            if not w.pages.command(cmd,finish):
                raise ValueError('不支持的页面命令')
    except Exception:
        w.cli_cancel = w.cli_pending = None
        raise
    if w.cli_pending is token:
        return dict(status='requested')
