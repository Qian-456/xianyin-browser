"""Local Qt boundary. Only explicit desktop commands reach the worker."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import re
from threading import Event
import time

from PySide6.QtCore import QObject, Signal, Slot, QStandardPaths, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFileDialog, QLabel
from . import native,costs
from .engine import Action, MODES, Result, execute
from .learning import SkillStore

HELP = """关闭当前页面 / 关闭第2个标签页 / 关闭 Chrome 里标题为“示例”的标签页\n关闭 WPS（一个窗口） / 退出 WPS（全部主窗口，复查进程），均需确认\n查看 WPS 的接口 / 查看 Chrome 版本 / 用 Markdown 打开文件 / 用 LibreOffice 导出 PDF\n桌面 成本 · 查看最近 8 次操作\n切换到微信 / 查看 WPS 的功能 / 找到微信的搜索框 / 打开 WPS 表格 / 打开 LibreOffice 演示\n打开 WPS，然后新建文档，写入“会议纪要” → 追加一行“周五复盘” → 保存到桌面，命名为周报\n桌面 汇总 地区 金额 100 / 桌面 笔记清单 / 桌面 打包 / 桌面 验包 / 桌面 媒体检查\n打开桌面上的周报 / 打开 Shotcut / 桌面 打开\n桌面 快速输入 第2行（整段替换）\n桌面 窗口 → 桌面 绑定 1 → 桌面 预览 / 桌面 控件
后台独占测试副本可用「桌面 后台 混合 读取」，仅支持非最小化记事本。「桌面 后台 导出副本」另存新文本。\n绑定记事本后可用「桌面 混合 读取」「桌面 学习 替换第2行为OMEGA」。默认混合，另有纯视觉（仅从首行可见的短英文单词测试页）。替换需确认，不自动保存。
「桌面 文件」读取 ODT、ODS、弦音示例 PPTX 或单轨 MLT。「桌面 拼接 2」按选取顺序各取前 2 秒，生成 25 fps 的 Shotcut 工程。「桌面 副本 Blue Harbor => Red Bay」生成新办公文件。
「桌面 技能」查看本机记录，「桌面 清除技能」删除。按打断停止。"""


def parse(text):
    background = text.startswith('后台 ')
    if background:
        text = text[3:].lstrip()
    match = re.fullmatch(r'(?:(混合|纯视觉|视觉|学习)\s*)?(读取|替换第([1-9]\d{0,4})行为(.{1,300}))',text)
    if not match:
        return None
    mode,_,index,value = match.groups()
    return Action(MODES[mode or '混合'], int(index)-1 if index else None, value, background)


def describe_file(path):
    if path.suffix.lower()=='.mlt':
        from .shotcut import inspect_timeline
        return '\n'.join(f"{Path(s['source']).name}  {s['start_frame']}–{s['end_frame']} 帧（不含末帧）"
                         for s in inspect_timeline(path)[:50])
    if path.suffix.lower()=='.pptx':
        from .slides import read_slides
        return '\n'.join(f"第{i}页  {' / '.join(row)}" for i,row in enumerate(read_slides(path),1))
    from .office import read_document
    doc = read_document(path)
    return '\n'.join([*doc.paragraphs,*(f"{k}  {row}" for k,rows in doc.sheets.items() for row in rows)])


def edit_copy(path, old, new):
    dst = path.with_name(path.stem+'-弦音-'+str(time.time_ns())+path.suffix)
    if path.suffix.lower()=='.pptx':
        from .slides import read_slides, replace_text
        pages = [i for i,row in enumerate(read_slides(path)) if old in row]
        if len(pages)!=1:
            raise ValueError("ambiguous")
        replace_text(path,dst,pages[0],old,new)
    elif path.suffix.lower() in ('.ods','.odt'):
        from .office import replace_once
        replace_once(path,dst,old,new)
    else:
        raise ValueError("unsupported")
    return dst


class Service(QObject):
    done = Signal(int, object)

    def __init__(self, assistant):
        super().__init__(assistant)
        self.a = assistant
        self.target = self.file = self.preview = self.last = None
        self.targets = []
        self.writer = None
        self.office_session = None
        self.writer_until = 0
        self.app_context = None
        self.app_until = 0
        self.serial = 0
        self.stop = Event()
        self.busy = False
        self.closed = False
        self.confirm_loop = None
        self.pool = ThreadPoolExecutor(max_workers=1,thread_name_prefix="desktop")
        self.db = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))/'desktop_skills.sqlite'
        self.cost_file = self.db.with_name('desktop_operations.jsonl')
        self.route_at = None
        self.running_cost = None
        self.done.connect(self.receive,Qt.QueuedConnection)

    def say(self,text):
        self.a.say(text,speak=False)

    def cancel(self):
        if self.confirm_loop is not None:
            self.confirm_loop.quit()
        if self.busy and not self.stop.is_set():
            self.stop.set()
            if not self.closed:
                self.say("正在停止。已发出的写入请在原窗口核对。")

    def shutdown(self):
        if self.closed:
            return
        self.closed = True
        self.cancel()
        if self.writer:
            self.pool.submit(self.writer.release)
        if self.office_session:
            self.pool.submit(self.office_session.close)
        self.pool.shutdown(wait=True)
        if self.running_cost:
            self.running_cost.finish('cancelled')

    def submit(self,work):
        self.serial += 1
        self.stop = Event()
        self.busy = True
        self.last = None
        seq = self.serial
        op = costs.current.get()
        self.running_cost = op
        if op:
            op.queued = True
        def job():
            try:
                if op:
                    with op.bind(), costs.step('worker',tool=False):
                        output = work(self.stop.is_set) if not self.stop.is_set() else '已停止'
                    if isinstance(output,Result):
                        op.row['result'] = output.status
                    elif isinstance(output,str) and op.row['result']=='unverified':
                        if output.startswith(('已打开 WPS 文字','WPS 文字 ·','已显示 WPS')):
                            op.row['result']='verified'
                        elif output.startswith('已请求'):
                            op.row['result']='requested'
                        elif output.startswith(('无法','未确认','WPS 操作未核实')):
                            op.row['result']='failed'
                else:
                    output = work(self.stop.is_set) if not self.stop.is_set() else '已停止'
            except Exception as e:
                if op:
                    op.row['result']='error'
                output = f'无法完成（{type(e).__name__}），请核对目标与格式。未自动重试。'
            if not self.closed:
                self.done.emit(seq,output)
        self.pool.submit(job)

    @Slot(int,object)
    def receive(self,seq,output):
        if self.closed or seq!=self.serial:
            return
        self.busy = False
        op,self.running_cost = self.running_cost,None
        if op and not op.finish('cancelled' if self.stop.is_set() else None):
            self.say('本次操作成本未能写入本机日志。')
        if self.stop.is_set():
            return
        if isinstance(output,Result):
            self.last = output
            if output.status!='verified':
                self.say(f'{output.status} · 未核实。请检查焦点、文档和行号，勿重复写入。')
                return
            route = ' · 已复用技能' if output.reused else ''
            self.say(f'已核对 {output.channel} · {output.elapsed_ms:.0f} ms{route}\n'+
                     '\n'.join(output.lines[:20])[:900])
        elif isinstance(output,bytes):
            pix = QPixmap()
            pix.loadFromData(output)
            self.preview = QLabel(self.a,Qt.Window)
            self.preview.setWindowTitle("弦音 · 本地窗口快照")
            self.preview.setPixmap(pix.scaled(900,600,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            self.preview.show()
        else:
            self.say(str(output)[:1800] or '未发现可读内容。')

    def confirm(self,prompt):
        from PySide6.QtCore import QEventLoop,QTimer
        from PySide6.QtWidgets import QFrame,QVBoxLayout,QHBoxLayout,QPushButton,QPlainTextEdit
        if self.closed or self.confirm_loop is not None:
            return False
        with costs.step('confirm',tool=False):
            a=self.a
            if a.side.isHidden():
                a.toggle()
            a.tabs.setCurrentWidget(a)
            card=QFrame(a)
            card.setObjectName('localApproval')
            box=QVBoxLayout(card)
            box.addWidget(QLabel('本机操作 · 等待确认'))
            detail=QPlainTextEdit()
            detail.setReadOnly(True)
            detail.setPlainText(prompt)
            detail.setMaximumHeight(112)
            box.addWidget(detail)
            buttons=QHBoxLayout()
            box.addLayout(buttons)
            loop=QEventLoop(card)
            self.confirm_loop=loop
            accepted=False
            def choose(value):
                nonlocal accepted
                accepted=value==1
                loop.exit(value)
            for name,code in [('取消',0),('允许这一次',1)]:
                button=QPushButton(name)
                button.setAutoDefault(False)
                button.clicked.connect(lambda checked=False,value=code:choose(value))
                buttons.addWidget(button)
            timer=QTimer(card)
            timer.setSingleShot(True)
            timer.timeout.connect(loop.quit)
            timer.start(60000)
            layout=a.layout()
            layout.insertWidget(layout.indexOf(a.composer),card)
            card.show()
            try:
                ok=loop.exec()==1 and accepted and not self.closed and not self.busy
            finally:
                self.confirm_loop=None
                timer.stop()
                card.hide()
                layout.removeWidget(card)
                card.deleteLater()
        if not ok:
            costs.status('cancelled')
        return ok

    def route(self,text,spoken=False):
        self.route_at = time.perf_counter()
        from .tab_close import parse as parse_tab
        tab = parse_tab(text)
        if tab is not None:
            return tab
        from .launcher import command
        from .wps_intent import parse as wps_plan
        from .features import parse as feature
        req = feature(text,self.app_context if time.monotonic()<self.app_until else None)
        if req is not None:
            return req
        plan = wps_plan(text, time.monotonic()<self.writer_until)
        if plan is not None:
            return plan
        self.writer_until = self.app_until = 0
        return command(text.strip(' 。！!') if spoken else text)

    def remember_app(self,name):
        from .features import app_name
        self.app_context = app_name(name)
        self.app_until = time.monotonic()+300
        if self.app_context!='WPS':
            self.writer_until = 0

    def close_tab(self,cmd):
        from PySide6.QtWidgets import QInputDialog
        from . import tab_close as tabs
        pages = self.a.w.pages
        local = cmd.app=='弦音'
        with costs.step('find_tabs'):
            choices = tabs.matches(cmd,tabs.internal(pages) if local else tabs.external(cmd.app))
        if not choices:
            costs.status('blocked')
            return self.say('未找到匹配的标签页，未操作窗口。')
        target = choices[0]
        if len(choices)>1:
            labels = [f'{i} · 窗口 {t.window} · 第 {t.number} 页 · {t.title[:100]}'
                      for i,t in enumerate(choices,1)]
            label,ok = QInputDialog.getItem(self.a,'关闭一个标签页','选择目标',labels,0,False)
            if not ok or label not in labels:
                costs.status('cancelled')
                return self.say('已取消。')
            target = choices[labels.index(label)]
        title = target.title[:120].replace('<','＜').replace('>','＞').replace('\n',' ')
        note = ''
        if target.last:
            note = '\n最后一页将换成首页。' if local else '\n这是最后一页，浏览器窗口也可能关闭。'
        if self.closed or self.busy or not self.confirm(
                f'只关闭 {cmd.app} 的第 {target.number} 个标签页？\n{title}{note}\n请先保存页面里的输入。'):
            costs.status('cancelled')
            return self.say('已取消。')
        if self.closed or self.busy:
            costs.status('busy')
            return
        if not local:
            return self.submit(lambda stop:tabs.close_external(cmd.app,target,stop))
        if target not in tabs.internal(pages):
            costs.status('blocked')
            return self.say('标签页已变化，未操作。')
        # Ask Chromium first, so an applicable beforeunload prompt can run.
        from PySide6.QtCore import QTimer
        view = target.key[0]
        page = view.page()
        timer = QTimer(page)
        timer.setSingleShot(True)
        op = costs.current.get()
        if op:
            op.queued = True
        def finish(status):
            if op and not op.closed and not op.finish(status) and not self.closed:
                self.say('本次操作成本未能写入本机日志。')
        def destroyed(*_):
            finish('unverified')
        def detach():
            page.destroyed.disconnect(destroyed)
            timer.stop()
            page.windowCloseRequested.disconnect(accepted)
            timer.deleteLater()
        def timeout():
            detach()
            finish('unverified')
            if not self.closed:
                self.say('未核实标签页关闭，未重试。')
        def accepted():
            detach()
            if not self.closed and target in tabs.internal(pages):
                pages.close(target.number-1)
                finish('verified')
                self.say('已关闭所选标签页。')
            else:
                finish('blocked')
        timer.timeout.connect(timeout)
        page.windowCloseRequested.connect(accepted)
        page.destroyed.connect(destroyed)
        timer.start(15000)
        try:
            with costs.step('close_one_tab'):
                page.triggerAction(page.WebAction.RequestClose)
        except Exception:
            detach()
            finish('error')
            raise

    def exit_app(self,app):
        from . import closing
        choices = closing.candidates(app)
        if not choices:
            costs.status('blocked')
            return self.say(f'未找到 {app} 主窗口。若仍在托盘，请使用托盘的退出菜单。')
        names = '\n'.join('· '+t.title[:100] for t in choices[:6])
        if len(choices)>6:
            names += f'\n另有 {len(choices)-6} 个窗口'
        names = names.replace('<','＜').replace('>','＞')
        if self.closed or self.busy or not self.confirm(
                f'退出 {app}？将请求关闭全部 {len(choices)} 个主窗口及其标签页。\n'
                f'{names}\n遇到保存提示会暂停，不会强制结束进程。'):
            costs.status('cancelled')
            return self.say('已取消。')
        if self.closed or self.busy:
            costs.status('busy')
            return
        self.writer_until = self.app_until = 0
        self.submit(lambda stop: closing.exit_app(app,choices,stop))

    def close_app(self,app):
        from PySide6.QtWidgets import QInputDialog
        from . import closing
        choices = closing.candidates(app)
        if not choices:
            costs.status('blocked')
            return self.say(f'没有找到可关闭的 {app} 主窗口。')
        if len(choices)>1:
            labels = [f'{i}  {t.title}' for i,t in enumerate(choices,1)]
            with costs.step('choose_close_window',tool=False):
                label,ok = QInputDialog.getItem(self.a,'选择要关闭的窗口',app,labels,0,False)
            if not ok or label not in labels:
                costs.status('cancelled')
                return self.say('已取消。')
            target = choices[labels.index(label)]
        else:
            target = choices[0]
        # Native titles are untrusted text. Never let a title supply Qt markup.
        title = target.title.replace('<','＜').replace('>','＞').replace('\n',' ')
        if self.closed or self.busy or not self.confirm(
                f'关闭 {app} 的这个窗口及其中的标签页？\n{title}\n保存提示由你处理。'):
            costs.status('cancelled')
            return self.say('已取消。')
        if self.closed or self.busy:
            costs.status('busy')
            return
        self.writer_until = self.app_until = 0
        self.submit(lambda stop: closing.request(app,target,stop))

    def feature(self,req,spoken):
        if req.action=='退出':
            if not self.closed and not self.busy:
                return self.exit_app(req.app)
            return
        if req.action=='关闭':
            if not self.closed and not self.busy:
                return self.close_app(req.app)
            return
        from .feature_run import perform,describe,windows,direct_page,prepare
        from .features import APPS
        if spoken and not self.confirm(f'在本机执行「{req.app} · {req.action}{req.feature}」？'):
            return self.say('已取消。')
        if self.busy or self.closed:
            return
        if req.action=='文件接口':
            return self.direct_file(req)
        link = None
        if req.action in ('打开','切换','列出','找到') and APPS[req.app] and not direct_page(req) and not windows(req.app):
            from .app_launch import shortcut
            from .launcher import desktop_dirs
            link = shortcut(req.app,desktop_dirs())
            if link and not self.confirm(f'先启动 {req.app}，再{req.action}{req.feature}？\n{link}'):
                return self.say('已取消。')
        if self.busy or self.closed:
            return
        self.remember_app(req.app)
        def run(stop):
            if link and not stop():
                prepare(req.app,link,stop)
            if req.action=='组件' and req.app=='WPS':
                from .direct import OfficeSession
                if self.office_session is None:
                    self.office_session = OfficeSession()
                result = perform(req,stop,self.office_session)
            else:
                result = perform(req,stop)
            costs.status(result[0])
            return describe(req,result)
        self.submit(run)

    def direct_file(self,req):
        from . import direct
        exporting = req.feature.startswith('导出')
        with costs.step('choose_source',tool=False):
            src,_ = QFileDialog.getOpenFileName(self.a,'选择本地文件')
        if not src or self.closed or self.busy:
            costs.status('cancelled')
            return
        if exporting:
            ext = '.'+req.feature[2:]
            default = Path(src).with_suffix(ext)
            with costs.step('choose_output',tool=False):
                dest,_ = QFileDialog.getSaveFileName(self.a,'生成新文件',str(default),'*'+ext)
            if not dest or self.closed or self.busy:
                costs.status('cancelled')
                return
            if Path(dest).suffix.lower()!=ext or Path(dest).exists():
                costs.status('blocked')
                return self.say('请选择后缀为 '+ext+' 的新文件。')
        def run(stop):
            if exporting:
                if direct.convert(src,dest,stop):
                    costs.status('verified')
                    return '已检查导出的文件结构 · '+dest
                return '没有核实导出结果。'
            if not stop():
                direct.launch_file(req.app,src)
                costs.status('requested')
                return '已请求 '+req.app+' 打开所选文件，尚未核实窗口。'
        self.submit(run)

    def shortcut(self,query,spoken):
        from .app_launch import shortcut,installed_wps,launch
        from .launcher import desktop_dirs
        link = shortcut(query,desktop_dirs())
        if not link:
            return False
        folder = installed_wps(link)
        if (spoken or not folder) and not self.confirm('请确认打开桌面快捷方式。\n'+str(link)):
            self.say('已取消。')
            return True
        if not self.closed and not self.busy:
            self.remember_app(query)
            if folder:
                self.writer_until = time.monotonic()+300
            self.submit(lambda stop:launch(link,stop,folder))
        return True

    def write_document(self,plan,spoken):
        if plan.question:
            return self.say(plan.question)
        if plan.home and self.shortcut('WPS Office',spoken):
            return
        if spoken and not self.confirm('在本机 WPS 文字执行这条语音指令？\n'+
                ('新建文档 ' if plan.create else '')+plan.text[:120]+
                (' 另存为 '+plan.save+'.docx' if plan.save else '')):
            return self.say('已取消。')
        if self.busy or self.closed:
            return
        self.remember_app('WPS')
        self.writer_until = time.monotonic()+300
        if self.writer is None:
            from .wps_writer import Writer
            self.writer = Writer()
        loc = QStandardPaths.DesktopLocation if plan.desktop else QStandardPaths.DocumentsLocation
        folder = Path(QStandardPaths.writableLocation(loc))
        if not plan.desktop:
            folder = folder/'弦音'
        if plan.launch or plan.create:
            self.say('正在打开 WPS…' if plan.launch else '正在新建 WPS 文档…')
        self.submit(lambda stop:self.writer.run(plan,folder,stop))

    def command(self,cmd,spoken=False):
        if self.confirm_loop is not None:
            return self.say("请先处理上一个本机操作。")
        start,self.route_at = self.route_at,None
        if isinstance(cmd,str) and cmd in ('成本','操作成本'):
            return self.say(costs.recent(self.cost_file))
        op = costs.Operation(self.cost_file,*costs.identify(cmd),start=start)
        try:
            with op.bind():
                return self.dispatch(cmd,spoken)
        except Exception:
            op.row['result']='error'
            raise
        finally:
            if not op.queued and not op.finish():
                self.say('本次操作成本未能写入本机日志。')

    def dispatch(self,cmd,spoken=False):
        if self.busy or self.a.v.voice.request or self.a.w.busy or self.a.manual.busy or self.a.player.active:
            costs.status("busy")
            return self.say("正在操作桌面，可先打断。")
        from .wps_intent import Plan
        from .features import Request
        from .tab_close import CloseTab
        if isinstance(cmd,CloseTab):
            return self.close_tab(cmd)
        if isinstance(cmd,Request):
            return self.feature(cmd,spoken)
        if isinstance(cmd,Plan):
            return self.write_document(cmd,spoken)
        if not spoken:
            report=re.fullmatch(r'汇总\s+(\S+)\s+(\S+)(?:\s+(\S+))?',cmd)
            if report:
                src,_=QFileDialog.getOpenFileName(self.a,'选择含表头的 UTF-8 CSV','','CSV (*.csv)')
                if not src:
                    return
                dst,_=QFileDialog.getSaveFileName(self.a,'新建明细与汇总表','','Calc (*.ods)')
                if not dst:
                    return
                def compile_report(cancelled):
                    from .workbook import csv_report
                    r=csv_report(src,dst,*report.groups(),cancelled=cancelled)
                    return f'已生成 {r.path.name} · {r.matched_rows}/{r.input_rows} 行 · {r.groups} 组 · 合计 {r.total}'
                return self.submit(compile_report)
            if cmd=='打包':
                paths,_=QFileDialog.getOpenFileNames(self.a,'选择要打包的本地文件')
                if not paths:
                    return
                dst,_=QFileDialog.getSaveFileName(self.a,'新建压缩包','','ZIP (*.zip)')
                if dst:
                    from .file_tools import pack
                    self.submit(lambda stop:pack(paths,dst,stop))
                return
            formats={'笔记清单':'笔记 (*.md *.txt)','验包':'ZIP (*.zip)',
                     '媒体检查':'媒体 (*.png *.jpg *.jpeg *.webp *.gif *.mp4 *.mov *.avi *.mkv *.webm)'}
            if cmd in formats:
                path,_=QFileDialog.getOpenFileName(self.a,cmd,'',formats[cmd])
                if not path:
                    return
                def analyze(stop):
                    from .file_tools import inspect_zip,notes,media
                    if cmd=='验包':
                        return inspect_zip(path,stop)
                    return (notes if cmd=='笔记清单' else media)(path)
                return self.submit(analyze)
        if cmd=='打开' or cmd.startswith('打开 '):
            if self.shortcut(cmd[2:].strip(),spoken):
                return
            from .launcher import open_local
            try:
                return self.say(open_local(cmd[2:].strip(),self.a,spoken,self.confirm))
            except OSError:
                return self.say('无法打开，请检查文件位置或应用是否已安装。')
        quick = re.fullmatch(r'快速输入\s*第([1-9]\d{0,4})行',cmd)
        if quick and not spoken:
            from PySide6.QtWidgets import QInputDialog
            t=self.target
            if not t or not t.background_ready():
                return self.say('请先绑定后台记事本。')
            idx=int(quick[1])-1
            text,ok=QInputDialog.getMultiLineText(self.a,'快速输入',
                f'{t.name} · 确定后整段替换第 {idx+1} 行（最多 32000 字）。')
            if not ok or not text:
                return self.say('已取消。')
            if self.busy or t!=self.target or not t.background_ready() or len(text)>32000:
                return self.say('窗口变化或超长，未输入。')
            return self.submit(lambda stop: execute(t,Action('hybrid',idx,text,True),stop))
        if cmd=='窗口' and not spoken:
            self.targets = [native.Target.bind(h) for h in native.windows()
                            if native.pid(h)!=os.getpid() and native.title(h)
                            and not native.u.IsIconic(h) and native.cls(h) not in ('Progman','Shell_TrayWnd')][:40]
            return self.say('输入「桌面 绑定 序号」\n'+'\n'.join(
                f'{i}  {t.name[:64]}' for i,t in enumerate(self.targets,1)))
        if re.fullmatch(r'绑定\s*[1-9]\d?',cmd) and not spoken:
            n = int(cmd[2:])
            if n<=len(self.targets) and self.targets[n-1].valid():
                self.target = self.targets[n-1]
                return self.say('已绑定 '+self.target.name)
            return self.say('请重新执行「桌面 窗口」。')
        if re.fullmatch(r'拼接 [1-9]\d?',cmd) and not spoken:
            paths,_ = QFileDialog.getOpenFileNames(self.a,'按对话框返回顺序拼接同尺寸 25 fps 视频','','视频 (*.avi *.mp4 *.mov *.webm *.mkv)')
            if not paths:
                return
            seconds = int(cmd[3:])
            if not self.confirm('请确认次序，每段前 '+str(seconds)+' 秒。\n'+'\n'.join(Path(p).name for p in paths)):
                return
            def compose(cancelled):
                from .shotcut import build_project
                dst = Path(paths[0]).with_name('弦音-'+str(time.time_ns())+'.mlt')
                if cancelled():
                    return '已取消'
                build_project(dst,[(p,0,seconds) for p in paths])
                return '已生成 '+str(dst)+'\n'+describe_file(dst)
            return self.submit(compose)
        if cmd=='文件' and not spoken:
            name,_ = QFileDialog.getOpenFileName(self.a,'选择本地文档或剪辑工程','','文档 (*.odt *.ods *.pptx *.mlt)')
            if name:
                self.file = Path(name)
                self.submit(lambda _: describe_file(self.file))
            return
        if cmd.startswith('副本 ') and self.file and not spoken:
            old,sep,new = cmd[3:].partition(' => ')
            if sep and old and new and self.confirm(f'从 {self.file.name} 生成新副本？\n{old} → {new}'):
                self.submit(lambda _: '已生成 '+str(edit_copy(self.file,old,new)))
            return
        if cmd in ('技能','清除技能') and not spoken:
            if cmd=='清除技能' and not self.confirm('清除全部本机桌面技能？'):
                return
            def skills(_):
                store = SkillStore(self.db)
                try:
                    if cmd=='技能':
                        return store.markdown()
                    store.clear()
                    return '已清除桌面技能。'
                finally:
                    store.close()
            return self.submit(skills)
        t = self.target
        if cmd=='后台 导出副本' and not spoken:
            if not t or not t.background_ready():
                return self.say('请先绑定后台记事本。')
            path,_ = QFileDialog.getSaveFileName(self.a,'新建 UTF-8 文本副本，无法覆盖已有文件','','文本 (*.txt)')
            if not path or Path(path).suffix.lower()!='.txt':
                return
            def save(cancelled):
                r = execute(t,Action('hybrid',background=True),cancelled)
                if r.status!='verified' or not t.background_ready() or cancelled():
                    return '文档已变化，未导出。'
                dst = Path(path)
                data = '\r\n'.join(r.lines).encode('utf-8')
                if native.read_lines(t.hwnd)!=list(r.lines) or cancelled() or not t.background_ready():
                    return '编辑区已变化，未导出。'
                with dst.open('xb') as f:
                    f.write(data)
                if dst.read_bytes()!=data:
                    return '副本未通过核验，请检查。'
                return '已导出 UTF-8 副本 '+str(dst)
            return self.submit(save)
        action = parse(cmd)
        if not (action or cmd in ('预览','控件')):
            return self.say(HELP)
        if not t or not t.valid():
            return self.say('请先用「桌面 窗口」选择并绑定未最小化的窗口。')
        if action and action.background and (spoken or not t.background_ready()):
            return self.say('后台操作只接受文字指令，请重新绑定未最小化、未被占用的记事本测试副本。')
        if action and action.index is not None:
            kind = '后台 · 仅操作测试副本' if action.background else '前台'
            if action.background and action.mode=='visual':
                kind += ' · 逐键输入可能中断，限每行一个英文单词的合成测试页'
            if not self.confirm(f'{kind} · {t.name}\n第 {action.index+1} 行改为「{action.value}」？\n请确认是测试副本。视觉输入要求从首行完整可见，无折行或空行。'):
                return self.say('已取消。')
        if self.busy or self.target!=t or not t.valid():
            return self.say('目标已变化，请重新选择。')
        if action and not action.background:
            t.activate()
        def run(cancelled):
            if not t.valid() or cancelled():
                return '窗口已变化。'
            if cmd in ('预览','控件'):
                if cmd=='预览':
                    from .visual import capture
                    data = capture(t.hwnd)
                else:
                    from .uia import inspect_window
                    data = '\n'.join(f"{r['role']}  {r['name']}" for r in inspect_window(t.hwnd))
                return data if t.valid() else '窗口已变化。'
            if not action.background:
                deadline=time.monotonic()+.18
                while not t.foreground() and time.monotonic()<deadline and not cancelled():
                    time.sleep(.01)
            store = SkillStore(self.db) if action.mode=='learning' else None
            try:
                return execute(t,action,cancelled,store,native.version(t.process))
            finally:
                if store:
                    store.close()
        self.submit(run)
