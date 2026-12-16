"""Manual, opt-in microphone trial. No inbox inspection or send capability."""
import json
import os
import sys
import time
from pathlib import Path
from datetime import datetime
from types import SimpleNamespace
import subprocess
from urllib.parse import urlencode
from unittest.mock import patch

os.environ['XIANYIN_STREAM_TOOLS'] = '0'
from PySide6.QtCore import QTimer, QUrl, QSettings, Qt
from PySide6.QtWidgets import (QApplication, QLabel, QPushButton, QPlainTextEdit,
                               QVBoxLayout, QWidget)
from PySide6.QtMultimedia import QAudioSource, QMediaDevices
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile

import bench_gmail_voice as bench
import qwen_live as live
import browser_tabs
import companion
from app import Browser


class MicTrial(bench.Trial):
    def __init__(self):
        super().__init__('live',None,0)
        self.frames = bytearray()
        self.anchors = []
        self.mic = None
        self.done_talking = False
        self.draft = None

    def start(self,audio):
        self.audio = audio
        self.origin = time.perf_counter()
        self.mic = QAudioSource(QMediaDevices.defaultAudioInput(),live.fmt(16000),audio)
        self.reader = self.mic.start()
        if self.reader is None:
            return self.finish('mic_unavailable')
        audio.mic = self.mic
        audio.reader = SimpleNamespace(readAll=self.capture)
        self.reader.readyRead.connect(audio.record)
        label.setText('正在录音，请说话。说完立即点「说完了」。')
        button.setText('说完了')
        button.setEnabled(True)
        QTimer.singleShot(14000,self.release)

    def capture(self):
        data = bytes(self.reader.readAll())
        self.frames.extend(data)
        self.anchors.append((len(self.frames)/32,(time.perf_counter()-self.origin)*1000))
        return data

    def release(self):
        if self.done_talking or self.complete or not self.mic or not self.q.active:
            return
        self.done_talking = True
        self.mark('release')
        print('release',file=sys.stderr,flush=True)
        button.setEnabled(False)
        label.setText('录音已停止，正在生成草稿。')
        self.audio.record()
        self.mic.stop()
        self.audio.mic = None
        if self.audio.samples:
            import base64
            self.q.send('input_audio_buffer.append',
                        audio=base64.b64encode(self.audio.samples).decode())
            self.audio.samples.clear()
        self.q.send('input_audio_buffer.commit')
        self.q.send('response.create')
        try:
            end = bench.endpoint_ms(self.frames)
            pos,at = next((p,t) for p,t in self.anchors if p>=end)
            self.row.update(tail=end,end=round(at-(pos-end),2))
        except (IndexError,ValueError,StopIteration):
            self.finish('no_speech')
        self.frames.clear()

    def dispatch(self,item):
        if self.complete or not self.done_talking:
            return
        super().dispatch(item)
        if item.get('name')=='draft_preview' and self.row.get('status')=='ok':
            self.draft = json.loads(item['arguments'])
            compose.setEnabled(True)

    def finish(self,status):
        if self.complete:
            return
        super().finish(status)
        self.frames.clear()
        print('result',status,file=sys.stderr,flush=True)
        button.setEnabled(False)
        label.setText('已生成本地草稿，未发送。请核对后决定是否打开 Gmail 写信页。'
                      if status=='ok' else '本次未通过核验，未发送。可关闭窗口。')
        QTimer.singleShot(0,self.q.close)

    def loaded(self,ok):
        if 'compose' in self.row and not self.row.get('compose_loaded'):
            self.mark('compose_loaded')
            self.row['compose_host_ok'] = ok and w.web.url().host()=='mail.google.com'
        elif 'loaded' not in self.row:
            super().loaded(ok)

    def open_url(self,url):
        if external:
            try:
                subprocess.Popen([str(chrome),bytes(url.toEncoded()).decode('ascii')])
            except OSError:
                self.row['launch_failed'] = True
                label.setText('Chrome 未启动，未发送邮件。')
        else:
            self.embedded(url)

    def open_compose(self):
        if not self.draft:
            return
        compose.setEnabled(False)
        self.mark('compose')
        print('compose',file=sys.stderr,flush=True)
        query = urlencode(dict(view='cm',fs='1',su='[弦音测试] '+self.draft['subject'],
                               body=self.draft['body']))
        self.original_url(QUrl(bench.GMAIL+'mail/u/0/?'+query))
        label.setText('请检查 Gmail 写信页。确认主题和正文都出现后点「已看到草稿」。不要发送。')
        confirm.setEnabled(True)


def toggle():
    if trial.origin is not None:
        return trial.release()
    button.setEnabled(False)
    label.setText('正在连接千问，请等录音提示。')
    trial.row['start'] = datetime.now().isoformat()
    trial.q.open(w.voice.workspace,w.voice.key,direct=w.voice.direct_voice())
    QTimer.singleShot(40000,lambda:trial.finish('timeout'))


def verified():
    trial.mark('user_verified')
    print('user_verified',file=sys.stderr,flush=True)
    label.setText('已记录。邮件未发送，可以关闭测试窗口。')
    confirm.setEnabled(False)


if __name__=='__main__':
    Path('output').mkdir(exist_ok=True)
    app = QApplication(sys.argv[:1])
    app.setApplicationName('XianyinMailExperiment')
    preview = bench.preview = QPlainTextEdit()
    preview.setReadOnly(True)
    external = '--chrome' in sys.argv
    if external:
        import winreg
        for root in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
            try:
                chrome = Path(winreg.QueryValue(root,r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe'))
                if chrome.is_file() and chrome.name.lower()=='chrome.exe':
                    break
            except OSError:
                pass
        else:
            sys.exit('Chrome is not registered')
    profile = QWebEngineProfile('XianyinGmail',app)
    local = QSettings(str(Path('output/mic.ini').resolve()),QSettings.IniFormat)
    local.setValue('ready',True)
    local.setValue('speak',False)
    companion.QSettings = browser_tabs.QSettings = lambda *a:local
    w = bench.w = Browser()
    w.assistant.remember.setChecked(False)
    assert w.voice.isq() and w.voice.key
    w.web.setPage(QWebEnginePage(profile,w.web))
    if not external:
        w.show()
    panel = QWidget()
    panel.setWindowTitle('弦音 · 现场语音测试')
    panel.setStyleSheet('QWidget {font: 15px "Microsoft YaHei"; padding:4px;}')
    panel.setWindowFlag(Qt.WindowStaysOnTopHint)
    layout = QVBoxLayout(panel)
    label = QLabel('点击开始后，麦克风音频实时发给千问，最多 14 秒。原音不保存。')
    button = QPushButton('开始并允许实时传给千问')
    compose = QPushButton('允许将主题和正文交给 Gmail，收件人留空，不发送')
    confirm = QPushButton('已看到草稿')
    for widget in (label,QLabel('打开邮箱，帮我给老板写封邮件，说项目进展顺利，明天提交报告。'),
                   button,preview,compose,confirm):
        layout.addWidget(widget)
    compose.setEnabled(False)
    confirm.setEnabled(False)
    trial = MicTrial()
    trial.embedded = trial.original_url
    trial.original_url = trial.open_url
    trial.row['chrome'] = external
    bench.original_session = live.session
    button.clicked.connect(toggle)
    compose.clicked.connect(trial.open_compose)
    confirm.clicked.connect(verified)
    w.web.loadFinished.connect(trial.loaded)
    panel.move(30,80)
    panel.resize(580,400)
    panel.show()
    panel.raise_()
    panel.activateWindow()
    panel.setAttribute(Qt.WA_DeleteOnClose)
    panel.destroyed.connect(app.quit)
    with (patch.object(live,'session',trial.config),
          patch.object(live.Audio,'start',lambda a:trial.start(a)),
          patch.object(trial.q,'handle_event',trial.event),
          patch.object(trial.q,'dispatch',trial.dispatch),
          patch.object(w.web,'setUrl',trial.url)):
        if '--smoke' in sys.argv:
            QTimer.singleShot(800,panel.close)
        app.exec()
        trial.row['stop'] = datetime.now().isoformat()
        if trial.origin is not None:
            print(json.dumps(trial.row),flush=True)
        w.shutdown()
        w.close()
