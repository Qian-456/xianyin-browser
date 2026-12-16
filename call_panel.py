import os
from PySide6.QtCore import Qt,QProcess,QSettings
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,
    QLineEdit,QCheckBox,QDialog,QFormLayout,QDialogButtonBox)
from voice import Voice
from planning_model import api_key
from qwen_live import Live,MODEL,endpoint

class Calls(QWidget):
    def __init__(self,w):
        super().__init__(w)
        self.w=w;self._session_key='';self.settings=QSettings('BrowserAssistantDemo','Voice')
        self.workspace=self.settings.value('workspace',os.environ.get('DASHSCOPE_WORKSPACE_ID',''))
        self.signed=self.active=self.muted=False
        self.layoutBox=box=QVBoxLayout(self);box.setSpacing(7);box.setContentsMargins(0,0,0,0)
        def row():
            h=QHBoxLayout();h.setSpacing(7);box.addLayout(h);return h
        def button(h,title,fn):
            b=QPushButton(title);h.addWidget(b);b.clicked.connect(fn);return b
        h=row();self.provider=QComboBox()
        self.provider.addItems(['千问 Omni 实时语音','Brah · OpenAI'])
        self.provider.setCurrentIndex(1 if self.settings.value('last','qwen')=='brah' else 0)
        h.addWidget(self.provider,1)
        self.config=button(h,'配置',self.configure)
        h=row();self.call=button(h,'开始通话',self.toggle);self.call.setObjectName('go')
        self.mic=button(h,'静音',self.mute)
        self.bbutton=QPushButton('打开 Brah');h.addWidget(self.bbutton)
        self.info=QLabel();self.info.setObjectName('mute');self.info.setWordWrap(True);self.info.setTextFormat(Qt.PlainText);box.addWidget(self.info)
        self.text=QLabel();self.text.setWordWrap(True);self.text.setTextFormat(Qt.PlainText);self.text.setMaximumHeight(65);box.addWidget(self.text)
        self.voice=Voice(w,self.bbutton,self.info);self.voice.on_panel=self.panel_state
        self.voice.proc.stateChanged.connect(self.sync)
        self.voice.proc.finished.connect(self.brah_ended)
        self.voice.proc.started.connect(self.sync)
        self.q=Live(self);self.q.turn.connect(lambda role,text:self.w.assistant.spoken(role,text));self.q.state.connect(self.qstatus);self.q.read.connect(self.voice.ask);self.q.navigate.connect(self.voice.navigate);self.q.tool.connect(self.voice.tool)
        self.q.ended.connect(self.ended);self.q.caption.connect(self.caption);self.q.interrupted.connect(self.voice.clear);self.q.interrupted.connect(lambda:self.w.assistant.interrupt(remote=True))
        self.provider.currentIndexChanged.connect(self.choose);self.choose()
    @property
    def key(self):
        # Resolve again at dial time so rotating the local key needs no restart.
        return api_key(self._session_key, self.settings.value('dashscopeConfig',''))

    def direct_voice(self):
        return self.settings.value('qwenDirect',False,type=bool)

    def isq(self):return self.provider.currentIndex()==0
    def choose(self,*_):
        self.last_end=''
        self.voice.clear();self.caption('')
        self.settings.setValue('last','qwen' if self.isq() else 'brah')
        self.voice.cloud=self.q if self.isq() else None
        if self.isq():
            state='已读取百炼配置' if self.key else '请配置百炼 API Key'
            self.info.setText('北京 · '+state+'。通话会发送语音并可能计费。')
        else:
            self.info.setText('打开 Brah 后在这里拨号。通话会向 OpenAI 发送语音。')
        self.sync()
    def sync(self,*_):
        running=self.voice.proc.state()!=QProcess.NotRunning
        q=self.isq();busy=self.q.ws is not None
        live=self.q.active if q else self.active
        self.provider.setEnabled(not running and not busy)
        self.config.setVisible(q);self.config.setEnabled(not busy)
        self.bbutton.setVisible(not q)
        self.bbutton.setText('断开语音服务' if running else '连接 OpenAI 语音')
        self.call.setText('挂断' if (busy if q else live) else '开始通话')
        if q and busy and not live:self.call.setText('取消连接')
        self.call.setEnabled(q or (running and self.voice.ready))
        if not q and not self.signed:self.call.setText('登录 OpenAI')
        self.mic.setEnabled(live)
        self.mic.setText('取消静音' if (self.q.muted if q else self.muted) else '静音')
    def panel_state(self,s):
        if self.isq():return
        self.signed=bool(s.get('signed'));self.active=bool(s.get('active'));self.muted=bool(s.get('muted'))
        if not self.active and self.voice.request:self.voice.reply('denied')
        status='已连接 · 可在此开始通话，语音交给 OpenAI' if self.signed else '点击上方「登录 OpenAI」授权'
        if self.active:status='麦克风已静音' if self.muted else {'connecting':'连接中','listening':'正在听','thinking':'正在思考','speaking':'正在回答'}.get(s.get('phase'),'通话中')
        self.info.setText(status);self.sync()
        if self.signed and getattr(self,'enter_pending',False):
            self.enter_pending=False;self.w.assistant.enter()
    def brah_ended(self,*_):
        self.signed=self.active=self.muted=False;self.sync()
    def caption(self,s):
        self.text.setText(s);self.text.setVisible(bool(s))
    def qstatus(self,status):
        self.info.setText(status if not self.q.muted else '已静音 · '+status);self.sync()
    def configure(self):
        if self.q.ws is not None:return False
        d=QDialog(self);d.setWindowTitle('千问实时语音 · 北京');d.setMinimumWidth(460)
        form=QFormLayout(d)
        form.addRow('模型',QLabel(MODEL))
        direct=QCheckBox('语音直连阿里云，不使用系统代理')
        direct.setChecked(self.direct_voice())
        form.addRow('连接方式',direct)
        workspace=QLineEdit(self.workspace);workspace.setPlaceholderText('选填，留空试用北京公共连接')
        token=QLineEdit();token.setEchoMode(QLineEdit.Password)
        token.setPlaceholderText('留空沿用当前密钥' if self.key else '百炼 API Key')
        form.addRow('业务空间 ID',workspace);form.addRow('API Key',token)
        form.addRow(QLabel('手动输入的密钥仅本次有效。留空复用已有配置。\n语音发送至阿里云百炼，网页字段须单独确认。建议戴耳机。'))
        msg=QLabel();msg.setStyleSheet('color:#ab4325');form.addRow(msg)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText('保存配置');buttons.button(QDialogButtonBox.Cancel).setText('取消')
        form.addRow(buttons);buttons.rejected.connect(d.reject)
        def save():
            try:endpoint(workspace.text().strip())
            except ValueError as e:msg.setText(str(e));return
            key=token.text().strip() or self.key
            if len(key)<8 or not key.isascii() or not key.isprintable() or ' ' in key:
                msg.setText('请填写有效的百炼 API Key');return
            self.workspace=workspace.text().strip();self._session_key=token.text().strip() or self._session_key
            self.settings.setValue('qwenDirect',direct.isChecked())
            self.settings.setValue('workspace',self.workspace);d.accept()
        buttons.accepted.connect(save)
        ok=d.exec()==QDialog.Accepted;token.clear();d.deleteLater()
        if ok:self.info.setText('本机已配置 · 点击开始通话后连接百炼并启用麦克风。')
        return ok
    def toggle(self):
        if self.isq():
            if self.q.ws is not None:self.q.close();return
            key=self.key
            if not key:
                self.configure();return
            try:self.q.open(self.workspace,key,direct=self.direct_voice())
            except ValueError as e:self.info.setText(str(e))
            self.sync()
        elif self.voice.ready and not self.signed:self.voice.send(dict(command='login'))
        elif self.voice.ready:self.voice.send(dict(command='hangup') if self.active else dict(command='call',context=self.w.assistant.context()))
    def mute(self):
        if self.isq():
            self.q.muted=not self.q.muted
            if self.q.audio:self.q.audio.samples.clear()
            self.info.setText('已静音 · 暂停发送麦克风音频' if self.q.muted else '正在听');self.sync()
        elif self.voice.ready:self.voice.send(dict(command='unmute' if self.muted else 'mute'))
    def call_status(self):
        if self.isq():
            if self.q.active:
                return '已接通 · '+('麦克风已静音' if self.q.muted else self.info.text())
            if self.q.ws is not None:
                return '正在连接千问 · 麦克风尚未开启'
            if self.last_end:
                return '未接通 · 麦克风关闭 · '+self.last_end
            return '未连接 · 麦克风关闭 · 点击「开始通话」连接千问'
        return self.info.text() if self.voice.proc.state()!=QProcess.NotRunning else '本地工具可用   ·   麦克风关闭'
    def ended(self,status):
        import page_guide
        page_guide.cancel(self.w)
        self.last_end=status
        self.voice.clear();self.info.setText(status);self.sync()
    def stop(self):
        self.q.close();self._session_key='';self.voice.stop()


