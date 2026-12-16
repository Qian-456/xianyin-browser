"""Local opt-in fixture recorder. No network access."""
import sys
import wave
from pathlib import Path
from PySide6.QtWidgets import QApplication, QWidget, QLabel, QPushButton, QVBoxLayout
from PySide6.QtCore import QTimer, Qt
from PySide6.QtMultimedia import QAudioSource, QMediaDevices
from qwen_live import fmt

app = QApplication([])
window = QWidget()
window.setWindowTitle('弦音 · 邮件测试 16 kHz')
window.setWindowFlag(Qt.WindowStaysOnTopHint)
window.setStyleSheet('QWidget {font: 16px "Microsoft YaHei";padding:6px;} QPushButton {padding:10px;}')
layout = QVBoxLayout(window)
note = QLabel('每句单独录制，最长 14 秒。说完后稍等半秒再点停止。\n确认后仅用于本次千问语音对照，最多回放 45 次。\n原音仅保留在本机实验目录，不上传 GitHub，不发邮件。')
layout.addWidget(note)
prompt = QLabel()
layout.addWidget(prompt)
record = QPushButton('开始录音')
accept = QPushButton('确认并允许千问测试')
layout.addWidget(record)
layout.addWidget(accept)
timer = QTimer(window)
timer.setSingleShot(True)
mic = QAudioSource(QMediaDevices.defaultAudioInput(),fmt(16000),window)
tasks = [('gmail','打开邮箱，帮我给老板写封邮件，说项目进展顺利，明天提交报告。')]
data = bytearray()
reader = None


def ready():
    prompt.setText('请说    '+tasks[0][1])
    accept.setEnabled(False)
    record.setText('开始录音')


def read():
    if reader is not None:
        data.extend(bytes(reader.readAll()))


def stop():
    global reader
    timer.stop()
    read()
    reader = None
    mic.stop()
    record.setText('重新录制')
    accept.setEnabled(len(data)>16000)
    prompt.setText(f'已停止    {len(data)/32000:.1f} 秒    '+tasks[0][1])


def toggle():
    global reader
    if reader is not None:
        return stop()
    data.clear()
    reader = mic.start()
    if reader is None:
        prompt.setText('无法开启麦克风')
        return
    reader.readyRead.connect(read)
    accept.setEnabled(False)
    record.setText('停止录音')
    prompt.setText('🔴 正在录音    '+tasks[0][1])
    timer.start(14000)


def save():
    name,_ = tasks.pop(0)
    path = Path(sys.argv[1])/('human-'+name+'.wav')
    with wave.open(str(path)+'.tmp','wb') as f:
        f.setparams((1,2,16000,0,'NONE','NONE'))
        f.writeframes(data)
    Path(str(path)+'.tmp').rename(path)
    if tasks:
        ready()
    else:
        prompt.setText('录制完成，谢谢！窗口即将关闭。')
        record.setEnabled(False)
        accept.setEnabled(False)
        QTimer.singleShot(1600,window.close)


record.clicked.connect(toggle)
accept.clicked.connect(save)
timer.timeout.connect(stop)
ready()
window.show()
window.raise_()
window.activateWindow()
app.exec()
mic.stop()
