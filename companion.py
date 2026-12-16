import json,sys,html,uuid
from pathlib import Path
from PySide6.QtCore import Qt,QEvent,QSettings,QTimer,QProcess,QUrl,QStandardPaths,QLocale
from PySide6.QtGui import QPainter,QColor,QRadialGradient,QPen
from PySide6.QtWidgets import (QWidget,QPushButton,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
 QListWidget,QListWidgetItem,QTextBrowser,QCheckBox,QFrame,QStackedWidget,QButtonGroup,QComboBox)
from PySide6.QtTextToSpeech import QTextToSpeech

def btn(box,title,fn,style=''):
    b=QPushButton(title);b.setCursor(Qt.PointingHandCursor);b.setObjectName(style)
    b.clicked.connect(lambda:fn());box.addWidget(b);return b

def label(box,title,name='mute'):
    a=QLabel(title);a.setObjectName(name);a.setWordWrap(True);a.setAlignment(Qt.AlignCenter)
    box.addWidget(a);return a

class Orb(QPushButton):
    mode=''
    def __init__(self,parent):
        super().__init__(parent)
        self.setFixedSize(94,94);self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAccessibleName('打开助手');self.setToolTip('打开助手   Alt + Shift + N')
        self.live=False;self.busy=False;self.phase=0.
        self.pulse=QTimer(self);self.pulse.timeout.connect(self.tick)
    def showEvent(self,e):
        super().showEvent(e);self.pulse.start(55)
    def hideEvent(self,e):
        self.pulse.stop();super().hideEvent(e)
    def tick(self):
        if self.window().isMinimized():return
        self.phase+=.055*(2.4 if self.live or self.busy else 1.5 if self.underMouse() else 1)
        self.update()
    def paintEvent(self,e):
        from math import sin,cos,pi
        from PySide6.QtGui import QPainterPath,QConicalGradient
        from PySide6.QtCore import QPointF
        t=self.phase;hot=self.underMouse()
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.translate(47,47+1.6*sin(t*1.7))
        s=(1.055 if hot else 1)+.022*sin(2*t)
        p.scale(s,s);p.setPen(Qt.NoPen)
        g=QRadialGradient(0,0,44)
        g.setColorAt(0,QColor('#c09569ff'));g.setColorAt(.64,QColor('#665b41ea'));g.setColorAt(1,QColor('#005b41ea'))
        p.setBrush(g);p.drawEllipse(QPointF(),44,44)
        g=QRadialGradient(0,0,32,12*sin(t),-13)
        for x,c in [(0,'#9a95ff'),(.52,'#6642c8'),(.85,'#37146f'),(1,'#8565eb')]:g.setColorAt(x,QColor(c))
        p.setBrush(g);p.drawEllipse(QPointF(),30,30)
        for k in range(3):
            a=QPainterPath()
            for i in range(81):
                z=i*pi/40
                r=27+3*sin(3*z+t+k*2)+2*sin(2*z-t*.8+k)
                xy=QPointF(r*cos(z),r*sin(z))
                if i:a.lineTo(xy)
                else:a.moveTo(xy)
            g=QConicalGradient(0,0,(t*48+k*120)%360)
            for x,c in [(0,'#007b55ff'),(.28,'#cc7bdcff' if k==0 else '#dde6bcff'),(.6,'#655e4cfa'),(1,'#007b55ff')]:g.setColorAt(x,QColor(c))
            p.setPen(QPen(g,1.35));p.setBrush(g);p.drawPath(a)
        p.setPen(QPen(QColor('#ffffff'),3.2,Qt.SolidLine,Qt.RoundCap))
        if self.mode:
            from call_feedback import glyph
            glyph(p,self.mode,t/2.4,'#ffffff')
        for i,h in enumerate([] if self.mode else [3,8,12,8,3]):
            h*=.83+(.48 if self.live or hot or self.busy else .18)*sin(t*3+i*1.3)
            p.drawLine(QPointF(i*6-12,-h),QPointF(i*6-12,h))
        if self.live or self.busy:
            p.setPen(QPen(QColor('#74ffdf' if self.live else '#faf3ff'),2.5,Qt.SolidLine,Qt.RoundCap))
            p.drawArc(-35,-35,70,70,int(t*90*16),1200)
        if self.live:
            p.setBrush(QColor('#64ffd9'));p.setPen(QPen(QColor('#191331'),2));p.drawEllipse(18,-29,12,12)
        p.end()



class Notes(QWidget):
    def __init__(self,settings,memory):
        super().__init__();self.s=settings;self.key='memory' if memory else 'tasks'
        box=QVBoxLayout(self);box.setSpacing(14)
        box.addSpacing(18)
        label(box,'我的记忆' if memory else '我的任务','head')
        label(box,'可随时删除，请勿记录密码。续聊默认关闭。' if memory else '勾选完成的任务，进度保存在本机。')
        row=QHBoxLayout();box.addLayout(row)
        self.entry=QLineEdit();self.entry.setMaxLength(500)
        self.entry.setPlaceholderText('例如，我更关注北京的岗位' if memory else '添加待办事项')
        row.addWidget(self.entry);btn(row,'添加',self.add,'go');self.entry.returnPressed.connect(self.add)
        self.items=QListWidget();box.addWidget(self.items);self.items.setWordWrap(True)
        try:
            for title,done in json.loads(settings.value(self.key,'[]')):self.insert(title,done)
        except (ValueError,TypeError):pass
        self.items.itemChanged.connect(self.save)
        btn(box,'删除选中项',self.remove)
    def insert(self,t,done):
        i=QListWidgetItem(t)
        if self.key=='tasks':i.setCheckState(Qt.Checked if done else Qt.Unchecked)
        self.items.addItem(i)
    def add(self,t=None):
        t=(t or self.entry.text()).strip()
        if t:self.insert(t,False);self.entry.clear();self.save()
    def remove(self):
        self.items.takeItem(self.items.currentRow());self.save()
    def values(self):
        return [(i.text(),i.checkState()==Qt.Checked) for i in (self.items.item(n) for n in range(self.items.count()))]
    def save(self,*_):
        self.s.setValue(self.key,json.dumps(self.values(),ensure_ascii=False))

class Assistant(QWidget):
    def __init__(self,w,side,tabs,outer,demo):
        super().__init__(side);self.w=w;self.v=v=w.voice;self.side=side;self.tabs=tabs;self.demo=demo
        self.s=QSettings('BrowserAssistantDemo','Companion' if not w.testing else 'CompanionTest')
        from desktop.service import Service
        self.desktop=Service(self)
        self.orb=Orb(w.centralWidget());w.centralWidget().installEventFilter(self)
        self.orb.clicked.connect(self.toggle);self.orb.raise_()
        side.setMinimumWidth(398)
        tabs.tabBar().hide()
        from tile_player import Player
        self.player=Player(w)
        from manual_controls import Manual
        self.manual=Manual(self)
        self.game_stop=btn(outer,'暂停 2048   ·   Esc',self.toggle_game,'go')
        self.game_stop.hide()
        self.header=QWidget();outer.insertWidget(0,self.header)
        top=QVBoxLayout(self.header);top.setContentsMargins(16,15,16,4);top.setSpacing(14)
        row=QHBoxLayout();top.addLayout(row)
        btn(row,'☰',self.setup).setToolTip('登录与设置')
        label(row,'弦音','head');row.addStretch()
        self.launch=btn(row,'连接语音',v.bbutton.click,'go')
        v.bbutton.clicked.connect(lambda:setattr(v,'enter_pending',self.tabs.currentIndex()==4))
        row.addWidget(v.call);btn(row,'收起',self.toggle)
        rail=QFrame();rail.setObjectName('rail');top.addWidget(rail)
        row=QHBoxLayout(rail);row.setContentsMargins(4,4,4,4);row.setSpacing(2)
        self.group=QButtonGroup(self)
        for n,title in enumerate(['对话','任务','记忆','网页']):
            b=btn(row,title,lambda n=n:tabs.setCurrentIndex(n),'pill');b.setCheckable(True);self.group.addButton(b,n)
        tabs.setTabText(0,'网页');tabs.insertTab(0,self,'对话')
        self.tasks=Notes(self.s,False);self.memory=Notes(self.s,True)
        self._session=None
        self.remember=QCheckBox('本机续聊 · 显示最近 10 条，通话带入最近 5 条')
        self.remember.setChecked(self.s.value('carry',False,type=bool))
        self.remember.toggled.connect(self.carry)
        if self.remember.isChecked():
            QTimer.singleShot(0,self.restore_chat)
        self.auto=QCheckBox('本次运行允许发送网页控件摘要给语音模型')
        self.share_verified=QCheckBox('本次运行允许验证后发给千问最多 4 条标题或短摘录')
        from chrome_reader import ChromeReader
        self.chrome=ChromeReader(self)
        self.chrome_enabled=QCheckBox('本次运行接收 Chrome 扩展授权的页面结构')
        self.chrome_enabled.toggled.connect(self.chrome.enable)
        for q in [self.remember,self.auto,self.share_verified,self.chrome_enabled]:self.memory.layout().addWidget(q)
        label(self.memory.layout(),'开启后通话还会带入最多 5 条偏好、4 条未完成任务、目标和状态。关闭续聊会清除近期对话，保留手动记忆和任务。控件摘要可能含私人信息。')
        btn(self.memory.layout(),'清除近期对话',self.erase)
        tabs.insertTab(1,self.tasks,'任务');tabs.insertTab(2,self.memory,'记忆')
        w.history.setMaximumHeight(78);tabs.widget(3).layout().addWidget(w.history)
        tabs.removeTab(4)
        self.welcome=QWidget();tabs.addTab(self.welcome,'设置')
        box=QVBoxLayout(self.welcome);box.setContentsMargins(30,20,30,25);box.setSpacing(16)
        back=QHBoxLayout();box.addLayout(back);back.addStretch();btn(back,'收起',self.toggle)
        box.addStretch();logo=Orb(self.welcome);logo.setAttribute(Qt.WA_TransparentForMouseEvents)
        box.addWidget(logo,0,Qt.AlignCenter)
        label(box,'你好，我是弦音','hero')
        label(box,'选一个语音服务，或直接使用本地工具。')
        box.addSpacing(12);box.addLayout(v.layoutBox.takeAt(0).layout())
        box.addWidget(v)
        self.engine=QComboBox()
        self.engine.addItem('默认搜索 · 必应','bing')
        self.engine.addItem('默认搜索 · Google','google')
        self.engine.setCurrentIndex(max(0,self.engine.findData(self.s.value('search_engine','bing'))))
        self.engine.currentIndexChanged.connect(lambda _:self.s.setValue('search_engine',self.engine.currentData()))
        box.addWidget(self.engine)
        box.addStretch();btn(box,'进入对话',self.enter,'go')
        label(box,'进入后可从左上角菜单更改设置')
        tabs.currentChanged.connect(self.tab)
        box=QVBoxLayout(self);box.setContentsMargins(18,0,18,18);box.setSpacing(12)
        self.stack=QStackedWidget();box.addWidget(self.stack,1)
        intro=QWidget();self.stack.addWidget(intro);col=QVBoxLayout(intro);col.setSpacing(12)
        col.addStretch()
        logo=Orb(intro);col.addWidget(logo,0,Qt.AlignCenter);logo.clicked.connect(lambda:self.entry.setFocus())
        label(col,'想让我做点什么？','hero')
        label(col,'可以读网页、整理结果，也能帮你记事。')
        col.addStretch()
        self.log=QTextBrowser();self.log.setOpenLinks(False);self.stack.addWidget(self.log)
        row=QHBoxLayout();box.addLayout(row)
        for t in ['读取本页','网页操作','生成报告','桌面']:
            btn(row,t,lambda t=t:self.run(t),'chip')
        self.filebtn=btn(box,'打开最近下载目录',self.folder,'chip');self.filebtn.hide()
        self.composer=QFrame();self.composer.setObjectName('composer');box.addWidget(self.composer)
        col=QVBoxLayout(self.composer)
        self.entry=QLineEdit();self.entry.setMaxLength(65536);self.entry.setPlaceholderText('试试「打开 WPS，新建文档，写入“周报”」')
        col.addWidget(self.entry);self.entry.returnPressed.connect(self.send)
        row=QHBoxLayout();col.addLayout(row)
        self.speak=QCheckBox('朗读');row.addWidget(self.speak)
        self.quick=QCheckBox('快捷指令')
        self.quick.setToolTip('仅运行明确的单步文字指令，如打开邮箱、搜索 Python 教程、冻结首行、第2段加粗、第1页移到第3页。取消勾选恢复普通对话。')
        row.addWidget(self.quick)
        self.cues=QCheckBox('提示音')
        self.cues.setToolTip('接通、挂断、连接失败和验证通过的短铃')
        self.cues.setChecked(self.s.value('voice_cues',True,type=bool))
        self.cues.toggled.connect(lambda on:self.s.setValue('voice_cues',on))
        v.q.cue.connect(self.play_cue)
        row.addStretch()
        self.cut=btn(row,'打断',self.interrupt,'chip')
        self.cut.setToolTip('停止回答和自动操作，保留通话  Esc')
        row.addWidget(v.mic);btn(row,'发送  ↑',self.send,'go')
        from call_feedback import VoiceBadge
        feedback=QHBoxLayout()
        feedback.addStretch()
        self.badge=VoiceBadge(self)
        feedback.addWidget(self.badge)
        self.status=label(feedback,'本地模式  ·  麦克风关闭')
        feedback.addStretch()
        feedback.addWidget(self.cues)
        box.addLayout(feedback)
        box.addWidget(v.text)
        self.tts=None
        if not w.testing:
            self.tts=QTextToSpeech(self)
            locales=[l for l in self.tts.availableLocales() if l.language()==QLocale.Chinese]
            if locales:self.tts.setLocale(locales[0]);self.speak.setChecked(self.s.value('speak',True,type=bool))
            else:self.speak.setEnabled(False);self.speak.setToolTip('系统中未找到中文语音包')
            self.speak.toggled.connect(self.audio)
        self.pending=None;self.proc=None;self.nav_pending=False

        self.clock=QTimer(self);self.clock.timeout.connect(self.refresh);self.clock.start(300);self.refresh()
        if w.testing or self.s.value('ready',False,type=bool):tabs.setCurrentIndex(0);self.tab(0)
        else:self.setup()
        if w.testing or type(w).__name__=='Demo':tabs.setCurrentIndex(3);self.orb.hide()
        else:side.hide()
    def play_cue(self,kind):
        from PySide6.QtGui import QGuiApplication
        if (self.w.testing or QGuiApplication.platformName() in ('offscreen','minimal')
                or not self.cues.isChecked()):return
        from call_feedback import tone,verified_pcm,play_local
        try:
            pcm=verified_pcm() if kind=='verified' else tone(kind)
            q=self.v.q
            if q.active and q.audio:
                q.audio.play(pcm)
            else:
                play_local(self,pcm)
        except Exception:
            self.w.statusBar().showMessage('语音提示不可用，仍可查看文字状态',4000)

    def eventFilter(self,o,e):
        if e.type()==QEvent.Resize:self.orb.move(o.width()-108,o.height()-110)
        return False
    def toggle(self):
        show=self.side.isHidden();self.side.setVisible(show);self.orb.setVisible(not show)
        if not show:self.orb.raise_()
    def setup(self):
        self.tabs.setCurrentIndex(4);self.tab(4)
    def enter(self):
        self.s.setValue('ready',True);self.tabs.setCurrentIndex(0)
    def tab(self,n):
        self.header.setVisible(n!=4)
        if n<4 and n>=0:self.group.button(n).setChecked(True)
    def audio(self,enabled):
        self.s.setValue('speak',enabled)
        if not enabled:self.tts.stop()
    def toggle_game(self):
        if self.player.active or self.player.pending:self.interrupt()
        elif self.player.here():self.run('玩2048')
    def refresh(self):
        if self.player.active and not self.player.current():self.player.stop()
        if self.manual.busy and not self.manual.current():self.manual.cancel()
        playing=self.player.active or self.player.pending or self.manual.busy
        hint={'tiles':'说「左」「右二步」接管，或输入「继续玩」','keys':'上下左右 · 输入「关闭方向控制」退出','chess':'试试「炮二平五」或「马八进七」','gomoku':'试试「天元」或输入坐标 H8'}
        self.entry.setPlaceholderText(hint.get(self.manual.mode(),'试试「打开象棋」或「开启方向控制」'))
        self.game_stop.setVisible(playing or (getattr(self.w,'web',None) is not None and self.player.here()))
        self.game_stop.setText('停止操作   ·   Esc' if playing else '自动玩 2048   ·   100 步')

        live=self.v.q.ws is not None or self.v.active
        mode=self.v.q.mode() if self.v.isq() else ''
        self.badge.set_mode(mode)
        for orb in self.side.findChildren(Orb)+[self.orb]:
            orb.mode=mode
            orb.busy=bool(playing or self.pending or self.proc or getattr(self,'fetching',None) or self.nav_pending or self.w.busy)
            if orb is not self.orb:orb.live=live
        if live!=self.orb.live:
            self.orb.live=live;self.orb.update()
            self.orb.setToolTip('通话中，点击展开' if live else '打开助手   Alt + Shift + N')
        start=not self.v.isq() and self.v.voice.proc.state()==QProcess.NotRunning
        self.launch.setVisible(start);self.v.call.setVisible(not start)
        self.v.mic.setVisible(live)
        self.cut.setVisible(bool(live or (self.tts and self.tts.state()==QTextToSpeech.Speaking)))
        status=self.v.call_status()
        if mode=='speaking':status='已接通 · 正在播报，可随时打断'
        elif mode=='hearing':status='已接通 · 听到你在说话'
        elif mode=='thinking':status='已接通 · 正在思考'
        if self.pending or self.proc:
            status+=' · '+('正在整理本地报告…' if self.proc else '正在读取本页…')
        self.status.setText(status)
        self.status.setToolTip(status)
        if live and self.tts and self.tts.state()==QTextToSpeech.Speaking:self.tts.stop()
    def interrupt(self,remote=False):
        import page_guide
        page_guide.cancel(self.w)
        if getattr(self.w,'cli_cancel',None):
            self.w.cli_cancel()
        self.desktop.cancel()
        if self.w.replan.plan:self.w.replan.cancel()
        if self.tts:self.tts.stop()
        self.player.stop()
        if not remote:self.manual.cancel()
        if remote:return
        self.cut_audio()
    def cut_audio(self):
        if self.v.q.active:self.v.q.cut()
        if self.v.active and not self.v.isq():self.v.voice.send(dict(command='interrupt'))
    def say(self,t,user=False,speak=True):
        self.stack.setCurrentIndex(1)
        color='#bba9ff' if user else '#96ddce'
        self.log.append(f'<p style="color:{color}"><b>{"你" if user else "弦音"}</b></p><p>'+html.escape(t).replace('\n','<br>')+'</p><br>')
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
        if speak and not user and self.speak.isChecked() and not self.v.active and self.v.q.ws is None:self.tts.say(t[:220])
    def send(self):
        s=self.entry.text().strip()
        if not s:return
        if not self.quick.isChecked() or s.strip(' 。！!') in ('取消任务','取消','停止','打断','停','暂停','停一下','停下','别说了'):
            self.entry.clear()
            return self.run(s)
        def allowed():
            return self.quick.isChecked() and self.entry.text().strip()==s and not (
                self.w.replan.held or self.w.replan.plan or self.nav_pending or self.pending
                or self.proc or self.w.busy or self.desktop.busy or self.manual.busy or self.player.active
                or self.v.active or self.v.q.ws is not None or self.v.voice.request
                or getattr(self.w,'cli_pending',None))
        if not allowed():
            return self.say('请先结束当前通话或操作。',speak=False)
        from xy_quick_office import plan,choose
        edit=plan(s)
        if edit:
            reply=choose(self,edit,s,allowed)
            if reply:
                self.entry.clear()
                self.say(s,True)
                self.say(reply,speak=False)
            return
        from xy_quick import match,execute,message
        argv=match(s)
        if not argv:
            from xy_search import search
            import re
            options = []
            if len(s)<=100 and re.search(r'\w',s):
                options = [i['title'] for i in search([s,'--limit','3'])['items']]
            hint = '可查阅 '+ '、'.join(options)+'（Ctrl+Shift+K）。' if options else ''
            return self.say('没有执行。'+hint+'可取消勾选「快捷指令」后再发送。',speak=False)
        self.entry.clear()
        self.say(s,True)
        self.say(message(execute(argv)))
    @property
    def session(self):
        # Load the checkpoint stack only for users who actually use memory.
        if self._session is None:
            from agent_session import Session
            self._session=Session(':memory:' if self.w.testing else None)
        return self._session

    def restore_chat(self):
        if not self.log.toPlainText() and self.remember.isChecked():
            for e in self.session.state().get('turns',[]):
                self.stack.setCurrentIndex(1)
                who='你' if e['role']=='user' else '弦音'
                self.log.append('<p><b>'+who+'</b><br>'+html.escape(e['text'])+'</p>')
    def erase(self):
        self.w._link_memory={}
        self.pending_route=None
        self.session.forget();self.log.clear();self.stack.setCurrentIndex(0)
    def carry(self,on):
        self.s.setValue('carry',on)
        if not on:self.erase()
    def context(self):
        if not self.remember.isChecked():return ''
        return self.session.context(self.memory.values(),self.tasks.values())
    def note(self,role,text):
        if self.remember.isChecked():self.session.note(role,text)
    def spoken(self,role,text):
        if not text:return
        if role=='user':
            self.say(text,user=True,speak=False)
            if self.w.replan.held:
                if text.strip(' 。！!') in ('继续','我已处理','复查','验证完成'):self.w.replan.resume()
                elif text.strip(' 。！!') in ('取消','停止','取消任务'):self.w.replan.cancel()
                return
        if role=='user':
            cmd=text.strip(' 。！!')
            if self.desktop.busy and cmd in ('停止','取消','打断','暂停','取消任务','接管'):
                self.desktop.cancel()
                return
            local=self.desktop.route(text,spoken=True)
            if local is not None and not self.w.replan.held:
                self.desktop.command(local, spoken=True)
                return
        self.note(role,text)
        if role=='user' and (self.manual.mode() or text.strip(' 。') in ('开启方向控制','关闭方向控制')):
            if text.strip(' ,，。！!、.') in ('停','停下','暂停','停一下','停止','别说了','打断','停止2048','暂停2048'):
                self.interrupt()
                return
            result=self.manual.handle(text,'speech')
            if result:
                if result!='口令已处理':self.say(result,speak=False)
                if self.tts:self.tts.stop()
                self.cut_audio()
                return
        if role=='assistant':
            self.stack.setCurrentIndex(1);self.log.append('<p><b>弦音</b><br>'+html.escape(text)+'</p>')
    def navigated(self,ok):
        if self.nav_pending:
            route=getattr(self,'pending_route',None)
            self.pending_route=None
            self.nav_pending=False
            if not ok:return self.say('网页未能加载，请检查网络或地址。')
            from navigation import observe,describe
            def done(d):
                if route and d['status']=='loaded':
                    from navigation import remember_link
                    remember_link(self.w,route)
                self.note('tool',d.get('game',d['status']))
                self.say(describe(d) or '已打开 '+(self.w.web.title() or self.w.web.url().host())[:80])
            observe(self.w,done)
    def run(self,t):
        if t=='记个任务':self.entry.setText('添加任务 ');self.entry.setFocus();return
        rp=self.w.replan
        cmd=t.strip(' 。！!')
        if cmd in ('取消任务','取消','停止','打断','停','暂停','停一下','停下','别说了'):
            rp.cancel();self.interrupt();return
        if rp.held:
            if cmd in ('我已处理','继续','复查','验证完成'):return rp.resume()
            if cmd.startswith('打开链接') or not cmd.startswith(('打开','访问','搜索','用 Chrome','用 Edge','新建标签页','新标签页','关闭标签页')):
                rp.display(rp.held);return self.say('当前页面受限，请先在原页面处理，或明确打开其他网页。',speak=False)
        if rp.plan or self.nav_pending:rp.cancel()
        local=self.desktop.route(t)
        if local is not None:
            if self.v.voice.request or self.w.busy or self.manual.busy or self.player.active:
                return self.say('请先停止当前操作。',speak=False)
            from desktop.wps_intent import Plan
            from desktop.features import Request
            if isinstance(local,(Plan,Request)):
                self.say(t if len(t)<=120 else t[:120]+'…',True)
            return self.desktop.command(local)
        manual=self.manual.handle(t,'text')
        if manual:
            if self.tts:self.tts.stop()
            self.cut_audio()
        else:self.interrupt()
        self.say(t,True)
        if t.strip(' 。！!') in ('停','停止','打断','停下','暂停','暂停2048','停止2048','别说了','停一下'):return
        if manual:return self.say(manual,speak=False)
        if t.startswith(('比价 ','日期 ','间隔 ')):
            from local_calc import calculate,describe
            return self.say(describe(calculate(t)))
        outcome=self.player.command(t)
        if outcome:return self.say(outcome,speak=False)
        if t in ('清除近期对话','清除对话'):return self.erase()
        if cmd in ('继续','继续上次任务','上次在做什么','上次在做什么？') and not (self.v.active or self.v.q.active):
            state=self.session.state()
            if not state.get('goal'):return self.say('未找到历史任务。可到「记忆」开启续聊。')
            self.say('上次的请求是「'+state['goal']+'」。我会重新查看当前网页，不自动重复之前的操作。')
            from navigation import observe,describe
            return observe(self.w,lambda d:self.say(describe(d) or '当前页面是 '+self.w.web.title()[:90]))
        if not t.startswith(('记住','添加任务','新建任务','填写 ','筛选 ','选择 ')):self.note('user',t)
        import re
        if t in ('翻译论文','用Luna翻译','翻译最近论文','翻译最近下载的论文'):
            if not hasattr(self,'paper'):return self.say('请先下载一篇论文。')
            return self.translate(self.paper)
        if self.w.pages.command(t,self.say):return
        from fetch_public import resolve
        if t.startswith('下载'):
            if resolve(t):return self.download(t)
            return self.say('请提供 GitHub 仓库地址、arXiv 编号或 JOSS 论文 DOI。')
        from web_actions import target,read
        if re.match(r'^(?:请)?(?:帮我)?(?:打开|访问|进入|前往|跳转到|搜索|搜一下|查找|在?(?:百度|必应|谷歌|google|boss直聘|github)\s*搜|https://)',t,re.I):
            u=target(t,self.demo,self.engine.currentData())
            from navigation import safe
            if not u:return self.say('请提供完整的 HTTPS 地址，或输入「搜索 关键词」。')
            if u!=self.demo and not safe(u):return self.say('此链接可能触发账户操作，请手动核对。')
            rp.reset_page()
            self.nav_pending=True
            self.w.web.setUrl(u)
            return
        for prefix,page,index in [('添加任务',self.tasks,1),('新建任务',self.tasks,1),('记住',self.memory,2)]:
            if t.startswith(prefix):
                val=t[len(prefix):].strip(' ：:，')
                if not val:return self.tabs.setCurrentIndex(index)
                page.add(val);return self.say('已存入本机'+('任务' if index==1 else '记忆')+'。')
        for word,page in [('任务',self.tasks),('记忆',self.memory)]:
            if t in (word,'我的'+word,'查看'+word,'列出'+word):return self.say('\n'.join(('已完成 · ' if done else '')+x for x,done in page.values()) or '暂时没有记录。')
        report=any(k in t for k in ['报告','整理','汇总'])
        if report or '读取' in t or '日薪' in t or t in ('读一下本页','读一下当前页','看看这个页面','读一下网页'):
            w=self.w
            if self.pending is not None or w.busy or self.proc:return self.say('上一次读取还在进行中。')
            if w.timer.isActive():return self.say('请先选取网页字段，或按 Esc 取消。')
            if w.key() not in w.rules and (w.web.url()!=self.demo or w.mode.currentIndex()!=0):
                if not report:
                    return read(w,lambda s:self.say(s if s else '未读到正文，请在网页面板选取字段进行识别。'))
                self.say('在网页面板点「选取字段」，再点页面中要读取的内容。之后就可以直接读取。')
                return self.tabs.setCurrentIndex(3)
            w.scan(rule=None if w.key() in w.rules else {'sel':'.row .pay'})
            self.pending=(w.gen,report);self.status.setToolTip('正在读取可见字段');self.wait();return
        if self.v.active and not self.v.isq():
            self.v.voice.send(dict(command='text',text=t));return
        q=self.v.q
        if q.active:
            q.send('conversation.item.create',item=dict(type='message',role='user',content=[dict(type='input_text',text=t)]))
            q.send('response.create');return
        self.say('本地可以读取本页、生成报告、添加任务或记住偏好。自由问答请先开启千问通话，或用 Brah 语音提问。')
    def wait(self):
        gen,report=self.pending;w=self.w
        if gen!=w.gen:self.pending=None;return self.say('页面已变化，请重新读取。')
        if w.busy:return QTimer.singleShot(120,self.wait)
        self.pending=None
        rows=[[r['label'],r['value'],r['source']] for r in w.rows if r['ok']]
        if not rows:return self.say(w.note.text())
        if not report:
            from web_actions import read
            summary='读到 %d 条记录。\n'%len(rows)+'\n'.join('  ·  '.join(r[:2]) for r in rows[:12])
            return read(w,lambda s:self.say(summary+'\n\n'+s))
        self.report(rows,gen)
    def report(self,rows,gen):
        p=self.proc=QProcess(self);p.setWorkingDirectory(str(Path(__file__).parent))
        def done(*_):
            if self.proc is not p:return
            self.proc=None;p.deleteLater()
            if gen!=self.w.gen:return self.say('页面发生变化，未生成报告。')
            try:
                response=json.loads(bytes(p.readAllStandardOutput()))
                text=response['result']['content'][0]['text']
                folder=Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))/'reports'
                folder.mkdir(parents=True,exist_ok=True)
                f=folder/(uuid.uuid4().hex+'.html')
                f.write_text(text,encoding='utf8')
            except (KeyError,IndexError,ValueError,OSError):return self.say('本地整理工具未能生成报告。')
            self.say(f'本地报告已打开，共 {len(rows)} 条。点击浏览器后退可返回原网页。')
            self.w.web.setUrl(QUrl.fromLocalFile(str(f)))
        p.finished.connect(done);p.errorOccurred.connect(lambda err:done() if err==QProcess.FailedToStart else None)
        p.start(str(Path(sys.executable).with_name('python.exe')),['-I','organize.py','--client'])
        p.write(json.dumps(rows).encode());p.closeWriteChannel()
        QTimer.singleShot(6000,p.kill)


    def download(self,t):
        if getattr(self,'fetching',None):return self.say('正在下载，请稍后再试。')
        p=self.fetching=QProcess(self)
        self.say('正在下载并检查文件。')
        def finished(*_):
            if self.fetching is not p:return
            self.fetching=None;p.deleteLater()
            try:
                result=json.loads(bytes(p.readAllStandardOutput()))
                if 'error' in result:return self.say('下载未完成，'+result['error'])
                f=Path(result['path'])
            except (ValueError,KeyError):return self.say('下载超时或进程不可用。')
            self.lastfile=f
            if f.suffix=='.pdf':self.paper=f
            self.tasks.insert('已下载 '+f.name,True);self.tasks.save()
            self.say('已校验并保存 '+f.name+'，共 '+str(result['size'])+' 字节。')
            self.filebtn.show()
            if '翻译' in t and f.suffix=='.pdf':
                translated=f.with_suffix('.zh.html')
                marker=f.with_suffix('.zh.sha256')
                if translated.exists() and marker.exists() and marker.read_text().strip()==result['sha']:
                    self.w.web.setUrl(QUrl.fromLocalFile(str(translated)))
                    self.say('已打开与原文匹配的本地中文译稿。')
                else:self.translate(f)
        p.finished.connect(finished)
        p.errorOccurred.connect(lambda e:finished() if e==QProcess.FailedToStart else None)
        p.start(str(Path(sys.executable).with_name('python.exe')),['-I',str(Path(__file__).with_name('fetch_public.py'))])
        p.write(json.dumps(t).encode());p.closeWriteChannel()
        QTimer.singleShot(85000,p.kill)
    def folder(self):
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.lastfile.parent)))


    def translate(self,f):
        from luna import Translator
        if not hasattr(self,'translator'):self.translator=Translator(self)
        self.translator.run(f)
