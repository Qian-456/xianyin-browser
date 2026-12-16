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
        if sources:
            t=sources.search_target(t)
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
        engine=getattr(self.w.assistant,'engine',None)
        u=target(t,self.w.assistant.demo,engine.currentData() if engine else 'bing')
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
            if u.host() in ('www.baidu.com','www.bing.com','www.google.com') and u.hasQuery():
                from PySide6.QtCore import QUrlQuery,QUrl
                key='wd' if u.host()=='www.baidu.com' else 'q'
                query=QUrlQuery(u).queryItemValue(key,QUrl.FullyDecoded)
                if query and u.path()==('/s' if key=='wd' else '/search'):
                    view=self.w.web
                    if (getattr(sources,'last_search',None)==(view,self.w.gen,u)
                            and time.monotonic()<sources.search_until
                            and view.url()==u and not view.page().isLoading()):
                        # Same utterance and document. Probe live state again, never replay content.
                        self.loading=True
                        return self.loaded(True)
                    self.pending_search=(view,u)
                    self.w.assistant.say('正在搜索「'+query[:160]+'」',speak=False)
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
                if d['status']=='loaded':
                    remember_link(self.w,self.route)
                    sources=getattr(self.cloud,'sources',None)
                    pending=getattr(self,'pending_search',None)
                    if sources and pending and pending==(self.w.web,self.w.web.url()):
                        sources.last_search=(self.w.web,self.w.gen,pending[1])
                        sources.search_until=time.monotonic()+12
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
            return self.safe_inspect(cid,fresh)
        if name=='browser_guide':
            import page_guide
            op=t if t in ('scan','clear') else 'show'
            auto=self.w.assistant.auto.isChecked()
            if op=='scan':
                self.guide_consent=True
            def guided(result):
                if self.request!=cid:return
                if self.gen!=self.w.gen:return finish('expired')
                if op=='scan' and result.get('items'):
                    if not auto:
                        self.scanned=False
                        self.body='\n'.join(result['items'])
                        return
                    if not self.w.assistant.auto.isChecked():return finish('denied')
                self.guide_consent=False
                self.clear()
                self.deliver(cid,result)
            return page_guide.run(self.w,op,t,guided,owner='voice')
        if name=='browser_follow':
            def navigate(u):
                if self.request!=cid or self.gen!=self.w.gen:return
                if self.w.assistant.remember.isChecked():self.route=(self.w.web.url(),u)
                self.go(u)
            return nav.follow(self.w,t,navigate,recover)
        if name=='browser_inspect' and t.strip().lower()=='chrome':
            text=self.w.assistant.chrome.text
            if not text or not self.cloud:return finish('no_authorized_chrome_snapshot')
            self.clear()
            return self.deliver(cid,dict(status='ok',source='Chrome',controls=text))
        if name=='browser_inspect':
            self.scanned=False
            if self.w.assistant.auto.isChecked():
                def inspected(s):
                    if self.request!=cid:return
                    if not self.w.assistant.auto.isChecked():return finish('denied')
                    self.clear();self.deliver(cid,dict(status='ok',controls=s[:1300]))
                return self.safe_inspect(cid,inspected)
            def preview(s):
                if self.request==cid:self.body=s
            return self.check_share(cid,lambda:nav.inspect(self.w,preview))
        if name=='browser_control':
            from chrome_reader import ACTION
            chrome=t.startswith('Chrome ')
            match=ACTION.fullmatch(t.removeprefix('Chrome '))
            if match:
                command=dict(id=match[1],action=match[2])
                grant=getattr(self,'structure_grant',None)
                self.structure_grant=None
                if not grant or grant[:3]!=(self.cloud,getattr(self.cloud,'notice_turn',None),chrome):
                    return finish('stale')
                if match.groups() not in grant[3] or time.monotonic()>grant[4]:
                    return finish('stale')
                if chrome:return finish(self.w.assistant.chrome.propose(command))
                def apply():
                    if self.request!=cid:return
                    self.w.js(nav.structure(command),lambda result:finish(result or 'stale'))
                return self.check_share(cid,apply)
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
        self.gen=self.w.gen
        self.timer.start()
        self.check_share(cid,lambda:self.read_snapshot(cid,read,scan_rule))
    def read_snapshot(self,cid,read,scan_rule):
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
            r=self.w.replan
            if (result.get('status')=='waiting_for_user' and result.get('reason')=='challenge'
                    and r.review_view is self.w.web and r.notice_turn is self.cloud.notice_turn
                    and cid!=self.cloud.local_search and self.cloud.active):
                # Complete the original tool once, after verification or cancellation.
                r.notice_call=cid
                return
        if self.cloud is not None and getattr(self.cloud,'pending',None)==cid:
            snapshot=result.get('controls') or result.get('page')
            if isinstance(snapshot,str) and '#' in snapshot:
                rows=snapshot.removeprefix('结构 · ').splitlines()
                actions={(row.split()[0][1:],action) for row in rows if row.startswith('#')
                         for action in row.split()[-1].split('/') if action in
                         ('expand','collapse','activate','left','right','up','down')}
                self.structure_grant=(self.cloud,getattr(self.cloud,'notice_turn',None),
                                      result.get('source')=='Chrome',actions,time.monotonic()+60)
        if self.cloud is not None:self.cloud.answer(cid,result)
        else:self.send(dict(id=cid,result=result))
    def review(self):
        if time.monotonic()>self.limit:return self.reply('expired')
        if self.loading:return
        if self.gen!=self.w.gen:return self.reply('expired')
        if self.dialog:
            if time.monotonic()>=self.next_review:
                self.next_review=time.monotonic()+1.25
                self.check_share(self.request,lambda:None)
            return
        if self.w.busy or self.body is None:return
        rows=[dict(label=r['label'][:45],value=r['value'][:80]) for r in self.w.rows if r['ok']][:8] if self.scanned else []
        if not rows and not self.body:return self.reply('no_visible_text')
        dest='Qwen' if self.cloud is not None else 'OpenAI'
        text=self.body+'\n\n'+'\n'.join(r['label']+'    '+r['value'] for r in rows)
        cid=self.request
        body=self.body
        self.body=None
        def show():
            self.body=body
            self.confirm(dest,text,lambda:self.reply('ok',rows))
        self.check_share(cid,show)
    def safe_inspect(self,cid,callback):
        import navigation
        def checked(text):
            if self.request==cid:
                self.check_share(cid,lambda:callback(text))
        self.check_share(cid,lambda:navigation.inspect(self.w,checked))

    def check_share(self,cid,ready):
        from replanner import PROBE,MESSAGES
        view=self.w.web
        def checked(data):
            if self.request!=cid:return
            if self.gen!=self.w.gen or view is not self.w.web or time.monotonic()>=self.limit:
                return self.reply('expired')
            if self.w.replan.held:return self.reply('blocked')
            state=(data or {}).get('state')
            if state in MESSAGES:
                self.clear()
                self.w.replan.pause(view,state)
                return self.deliver(cid,dict(status='waiting_for_user' if state!='denied' else 'blocked',reason=state))
            page=view.page() if hasattr(view,'page') else view
            if not data or state or page.isLoading():return self.reply('no_visible_text')
            ready()
        self.w.js(PROBE,checked)

    def confirm(self,provider,text,accept):
        from web_share import ShareBar,message
        a=self.w.assistant
        if a.desktop.confirm_loop is not None:return self.reply('busy')
        card=ShareBar(a,provider,text)
        self.next_review=time.monotonic()+1.25
        self.dialog=card
        buttons=card.buttons
        def answer(ok):
            if self.dialog is not card or not buttons.isEnabled():return
            if ok and not (card.review.isChecked() and buttons.isVisible()):return
            card.setEnabled(False)
            if not ok:return self.reply('denied')
            self.check_share(self.request,lambda:accept() if self.dialog is card else None)
        buttons.accepted.connect(lambda:answer(True))
        buttons.rejected.connect(lambda:answer(False))
        a.layout().insertWidget(a.layout().indexOf(a.composer),card)
        card.show()
        def pending():
            self.info.setText(message(a.s,'pending'))
        card.language_changed.connect(pending)
        pending()

    def clear(self):
        if getattr(self,'guide_consent',False):
            import page_guide
            page_guide.cancel(self.w)
            self.guide_consent=False
        self.route=None
        self.pending_search=None
        self.loading=False;self.body=None;self.timer.stop();self.request=None
        if self.dialog:
            old=self.dialog;self.dialog=None;old.close();old.deleteLater()
    def reply(self,status,rows=None):
        if status=='ok':self.guide_consent=False
        if self.request:self.deliver(self.request,dict(status=status,rows=rows or [],page=self.body if status=='ok' else ''))
        self.clear()
        from web_share import message
        self.info.setText(message(getattr(getattr(self.w,'assistant',None),'s',None),status))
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


