"""Local opt-in Brah voice companion for the Windows prototype."""
import json, secrets, uuid, re, time
from pathlib import Path
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Qt
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QMessageBox

class Voice(QObject):
    def __init__(self,window,button,status):
        super().__init__(window)
        self.loading=False;self.body=None;self.cloud=None;self.on_panel=lambda s:None
        self.w=window;self.button=button;self.info=status
        self.brah=Path(__file__).resolve().parents[1]/'用Brah玩我的世界'/'brah'
        self.proc=QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedErrorChannel)
        self.proc.finished.connect(self.stopped)
        self.proc.errorOccurred.connect(lambda e:self.stopped() if e==QProcess.FailedToStart else None)
        self.server=QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        self.server.newConnection.connect(self.accept)
        self.socket=None;self.ready=False;self.request=None;self.dialog=None
        self.timer=QTimer(self);self.timer.setInterval(100);self.timer.timeout.connect(self.review)
        self.boot=QTimer(self);self.boot.setSingleShot(True);self.boot.setInterval(18000)
        self.boot.timeout.connect(self.stop)
        self.button.clicked.connect(self.toggle)
    def toggle(self):
        if self.proc.state()!=QProcess.NotRunning:return self.stop()
        exe=self.brah/'node_modules/electron/dist/electron.exe'
        if not exe.is_file() or not (self.brah/'src/xunye-link.mjs').exists():
            self.info.setText('找不到已接入的 Brah，请检查本机路径。');return
        self.start(str(exe),['.'],self.brah)
    def start(self,exe,args,cwd):
        pipe='xunye-'+uuid.uuid4().hex
        self.secret=secrets.token_hex(32)
        if not self.server.listen(pipe):
            self.info.setText('无法启动本地语音连接。');return
        env=QProcessEnvironment.systemEnvironment()
        env.insert('XUNYE_SESSION',pipe);env.insert('XUNYE_SECRET',self.secret)
        env.remove('DASHSCOPE_API_KEY');env.remove('BRAH_REALTIME_PROBE');env.remove('ELECTRON_RUN_AS_NODE')
        self.proc.setProcessEnvironment(env);self.proc.setWorkingDirectory(str(cwd))
        self.info.setText('正在连接语音服务…');self.button.setText('关闭语音助手')
        self.boot.start();self.proc.start(exe,args)
    def accept(self):
        s=self.server.nextPendingConnection()
        if self.socket is not None:s.abort();return
        self.socket=s;self.server.close()
        s.setReadBufferSize(65536)
        s.readyRead.connect(self.receive)
        s.disconnected.connect(self.disconnected)
        if s.bytesAvailable():self.receive()
    def disconnected(self):
        if self.sender()!=self.socket:return
        self.ready=False;self.clear()
        self.info.setText('Brah 已断开')
    def send(self,obj):
        if self.socket and self.socket.isWritable():
            self.socket.write((json.dumps(obj,ensure_ascii=False)+'\n').encode())
            self.socket.flush()
    def receive(self):
        s=self.socket
        if not s:return
        if s.bytesAvailable()>=65536:return s.abort()
        while s.canReadLine():
            try:m=json.loads(bytes(s.readLine()))
            except ValueError:return s.abort()
            if not isinstance(m,dict):return s.abort()
            if not self.ready:
                if not secrets.compare_digest(str(m.get('hello','')).encode(),self.secret.encode()):return s.abort()
                self.ready=True;self.boot.stop();self.send(dict(ready=True))
                self.info.setText('已连接 · 点击开始通话 开始语音。字段须逐次确认。')
            elif m.get('interrupt'):
                self.w.assistant.interrupt(remote=True)
                if self.request:self.reply('denied')
            elif m.get('turn') in ('user','assistant') and isinstance(m.get('text'),str):
                self.w.assistant.spoken(m['turn'],m['text'][:600])
            elif isinstance(m.get('panel'),dict):
                self.on_panel(m['panel'])
            elif m.get('mode'):
                if m['mode']=='call':self.info.setText('通话浮窗 · 试说“读一下浏览器助手表格，比较日薪”')
                else:
                    if self.request:self.reply('denied')
                    self.info.setText('已连接 · 点击开始通话 开始语音。')
            elif m.get('action') in ('open','read','tool') and re.fullmatch('[a-f0-9-]{36}',str(m.get('id',''))):
                if m['action']=='open':self.navigate(m['id'],str(m.get('target','')))
                elif m['action']=='tool':self.tool(m['id'],m.get('name'),str(m.get('target','')))
                else:self.ask(m['id'])
    def navigate(self,cid,t):
        from web_actions import target
        from navigation import safe
        if self.request or self.w.replan.plan or self.w.busy or self.w.timer.isActive():return self.deliver(cid,dict(status='busy'))
        sources=getattr(self.cloud,'sources',None)
        if sources and sources.blocked:
            u=target(t,self.w.assistant.demo)
            if not sources.allowed(self.w.web,u,t):
                sources.handoff=True
                return self.deliver(cid,dict(status='waiting_for_user'))
            sources.open_tab(self.w.pages)
            self.begin(cid)
            return self.go(u)
        if self.w.replan.held:return self.deliver(cid,dict(status='blocked'))
        if t.startswith('打开链接 '):return self.tool(cid,'browser_follow',t[5:])
        u=target(t,self.w.assistant.demo)
        if not u or (u!=self.w.assistant.demo and not safe(u)):return self.deliver(cid,dict(status='invalid_target'))
        self.begin(cid);self.go(u)
    def begin(self,cid):
        self.route=None
        self.request=cid;self.body=None;self.gen=self.w.gen;self.limit=time.monotonic()+38
        self.timer.start()
    def go(self,u):
        sources=getattr(self.cloud,'sources',None)
        if sources:
            from voice_sources import site
            sources.requested=site(u.host())
        self.loading=True
        self.w.web.setUrl(u)
    def complete(self,cid,status):
        if self.request==cid:
            self.clear()
            self.deliver(cid,dict(status=status))
    def loaded(self,ok):
        if self.loading and self.request:
            from navigation import observe,remember_link
            cid=self.request
            if not ok:return self.complete(cid,'failed')
            def report(d):
                if self.request!=cid:return
                if d['status']=='loaded':remember_link(self.w,self.route)
                self.w.assistant.note('tool',d.get('game',d['status']))
                self.clear();self.deliver(cid,d)
            observe(self.w,report)
    def tool(self,cid,name,t):
        if getattr(getattr(getattr(self.w,'assistant',None),'desktop',None),'busy',False):
            return self.deliver(cid,dict(status='busy'))
        sources=getattr(self.cloud,'sources',None)
        if sources and sources.blocked and (sources.handoff or sources.view is not self.w.web
                or name not in ('local_calc','browser_inspect')):
            return self.deliver(cid,dict(status='waiting_for_user'))
        if self.w.replan.held:return self.deliver(cid,dict(status='blocked'))
        if self.w.replan.plan:return self.deliver(cid,dict(status='busy'))
        import navigation as nav
        if name=='local_calc':
            from local_calc import calculate
            return self.deliver(cid,calculate(t))
        if self.request or self.w.busy or self.w.timer.isActive():return self.deliver(cid,dict(status='busy'))
        self.begin(cid)
        if name=='codex_advice':
            return self.ask_codex(cid,t)
        def finish(status):self.complete(cid,status)
        def recover(status):
            if self.request!=cid:return
            if not self.w.assistant.auto.isChecked() or status not in ('not_found','ambiguous','not_applied','value_reset'):
                return finish(status)
            def fresh(s):
                if self.request!=cid:return
                if not self.w.assistant.auto.isChecked():return finish(status)
                self.clear()
                self.deliver(cid,dict(status=status,controls=s[:1300],
                    hint='仅根据新控件修正。重名请询问，已写入或被重置时不要重复操作。'))
            return nav.inspect(self.w,fresh)
        if name=='browser_follow':
            def navigate(u):
                if self.request!=cid or self.gen!=self.w.gen:return
                if self.w.assistant.remember.isChecked():self.route=(self.w.web.url(),u)
                self.go(u)
            return nav.follow(self.w,t,navigate,recover)
        if name=='browser_inspect':
            self.scanned=False
            if self.w.assistant.auto.isChecked():
                def inspected(s):
                    if self.request!=cid:return
                    if not self.w.assistant.auto.isChecked():return finish('denied')
                    self.clear();self.deliver(cid,dict(status='ok',controls=s[:1300]))
                return nav.inspect(self.w,inspected)
            return nav.inspect(self.w,lambda s:setattr(self,'body',s) if self.request==cid else None)
        if name=='browser_control':
            player=self.w.assistant.player
            if t.strip() in ('暂停2048','停止2048','暂停','停止'):
                player.stop();self.w.assistant.manual.cancel();return finish('paused')
            outcome=self.w.assistant.manual.handle(t,'tool') or player.command(t)
            if outcome:return finish('started' if player.active or player.pending or self.w.assistant.manual.busy else 'not_applied')
            import form_controls as fc
            def result(msg):
                if msg.startswith('已核对') or msg.startswith('已设置'):finish('verified')
                elif msg.startswith('已点击'):finish('clicked_check_result')
                elif msg.startswith('已取消'):finish('denied')
                elif msg.startswith('复核失败'):recover('value_reset')
                else:recover('not_applied')
            if t.startswith(('点选候选 ','点选日期 ','筛选 ','填写 ','选择 ')) and fc.control(self.w,t,result,lambda:self.request==cid and time.monotonic()<self.limit):return
        finish('invalid_arguments')


    def ask(self,cid):
        sources=getattr(self.cloud,'sources',None)
        if sources and sources.blocked:
            return self.deliver(cid,dict(status='waiting_for_user'))
        if self.w.replan.held:return self.deliver(cid,dict(status='blocked'))
        from web_actions import read,scan_rule
        if self.request or self.w.busy or self.w.timer.isActive():return self.deliver(cid,dict(status='busy',rows=[]))
        self.request=cid;self.body=None;self.limit=time.monotonic()+39
        self.w.watch.setChecked(False)
        rule=scan_rule(self.w)
        self.scanned=bool(rule)
        if rule:self.w.scan(rule=rule)
        self.gen=self.w.gen
        def done(s):
            if self.request==cid:self.body=s
        read(self.w,done);self.timer.start()
    def deliver(self,cid,result):
        sources=getattr(self.cloud,'sources',None)
        if (sources and self.cloud.pending==cid and result.get('status') in ('blocked','waiting_for_user')
                and result.get('reason') in ('challenge','denied','login')):
            result=sources.blocked_result(self.w.web,result['reason']) or result
        if self.cloud is not None:self.cloud.answer(cid,result)
        else:self.send(dict(id=cid,result=result))
    def ask_codex(self,cid,question):
        import navigation
        if not question.strip() or self.cloud is None:
            return self.reply('invalid_arguments')
        self.advisor_view=self.w.web
        self.advisor_url=self.w.web.url().toString()
        def show(controls):
            if self.request!=cid or not self.advisor_current():return
            controls=controls[:1600]
            def start():
                from threading import Event,Thread
                from concurrent.futures import Future
                from codex_advisor import advise
                if self.request!=cid or not self.advisor_current():return
                cancel=self.advisor_cancel=Event()
                result=self.advisor_result=Future()
                self.limit=time.monotonic()+38
                self.info.setText('Codex 正在分析下一步 · 可打断')
                def work():
                    try:result.set_result(advise(question,controls,cancel))
                    except Exception:result.set_result(dict(status='error',reason='codex_unavailable'))
                Thread(target=work,daemon=True).start()
            self.confirm('将以下内容发给 Codex？建议会返回千问，消耗 Codex 额度。',
                         question+'\n\n'+controls,'仅发送这一次',start)
        navigation.inspect(self.w,show)

    def advisor_current(self):
        return (self.gen==self.w.gen and self.w.web is self.advisor_view
                and self.w.web.url().toString()==self.advisor_url and self.cloud is not None
                and self.cloud.pending==self.request and not self.w.replan.held)

    def review(self):
        if getattr(self,'advisor_view',None) is not None:
            if time.monotonic()>self.limit or not self.advisor_current():
                return self.reply('expired')
            future=getattr(self,'advisor_result',None)
            if future and future.done():
                cid=self.request
                result=future.result()
                self.clear()
                self.info.setText('Codex 建议已返回，执行前需核对页面' if result.get('status')=='advice'
                                  else 'Codex 暂不可用，继续使用本地工具')
                self.deliver(cid,result)
            return
        if time.monotonic()>self.limit:return self.reply('expired')
        if self.loading:return
        if self.gen!=self.w.gen:return self.reply('expired')
        if self.w.busy or self.dialog or self.body is None:return
        rows=[dict(label=r['label'][:45],value=r['value'][:80]) for r in self.w.rows if r['ok']][:8] if self.scanned else []
        if not rows and not self.body:return self.reply('no_visible_text')
        dest='千问' if self.cloud is not None else 'OpenAI'
        text=self.body+'\n\n'+'\n'.join(r['label']+'    '+r['value'] for r in rows)
        self.confirm('本次将以下网页内容发给'+dest+'？',text,'仅发送这一次',lambda:self.reply('ok',rows))
    def confirm(self,title,text,yes,accept):
        from PySide6.QtWidgets import QDialog,QVBoxLayout,QPlainTextEdit,QDialogButtonBox,QLabel
        d=QDialog(self.w);self.dialog=d;d.setWindowTitle('弦音 · '+title);d.resize(530,355)
        box=QVBoxLayout(d);box.addWidget(QLabel(title))
        area=QPlainTextEdit();area.setReadOnly(True);area.setPlainText(text);box.addWidget(area)
        buttons=QDialogButtonBox(QDialogButtonBox.Yes|QDialogButtonBox.No);box.addWidget(buttons)
        buttons.button(QDialogButtonBox.Yes).setText(yes)
        no=buttons.button(QDialogButtonBox.No);no.setText('取消');no.setDefault(True);no.setFocus()
        buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject)
        def answer(code):
            if self.dialog is not d:return
            self.dialog=None
            if code==QDialog.Accepted and self.gen==self.w.gen and time.monotonic()<self.limit:accept()
            else:self.reply('denied')
            d.deleteLater()
        d.finished.connect(answer);d.open();d.raise_();d.activateWindow()


    def clear(self):
        if getattr(self,'advisor_cancel',None):self.advisor_cancel.set()
        self.advisor_cancel=self.advisor_result=self.advisor_view=self.advisor_url=None
        self.route=None
        self.loading=False;self.body=None;self.timer.stop();self.request=None
        if self.dialog:
            old=self.dialog;self.dialog=None;old.close();old.deleteLater()
    def reply(self,status,rows=None):
        if self.request:self.deliver(self.request,dict(status=status,rows=rows or [],page=self.body if status=='ok' else ''))
        self.clear()
        self.info.setText('已发送本次快照 · 自动更新已暂停' if status=='ok' else '本次未共享字段')
    def stopped(self,*args):
        self.boot.stop();self.clear();self.server.close();self.ready=False
        if self.socket:
            s=self.socket;self.socket=None;s.abort();s.deleteLater()
        self.button.setText('打开 Brah 语音助手');self.info.setText('未连接 · 点击 Call 后使用云端语音')
    def stop(self):
        self.stopped()
        if self.proc.state()!=QProcess.NotRunning and not self.proc.waitForFinished(2200):
            self.proc.terminate()
            if not self.proc.waitForFinished(1200):self.proc.kill();self.proc.waitForFinished(1000)


