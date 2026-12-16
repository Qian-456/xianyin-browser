"""Local, optional call cues and compact state animation."""
from array import array
from functools import lru_cache
from math import pi, sin, cos
from PySide6.QtCore import Qt, QPointF, QTimer, QBuffer, QIODevice
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget
from PySide6.QtMultimedia import QAudioSink

COLORS = dict(connecting='#b6a4ff', listening='#65eed1', hearing='#56e6ff',
              thinking='#ffc680', speaking='#9bafff', muted='#a8afc7')
LABELS = dict(connecting='连接中', listening='正在听', hearing='听到你在说话',
              thinking='思考中', speaking='正在播报', muted='麦克风静音')


@lru_cache(maxsize=3)
def tone(kind):
    notes = {'connected':(659,988),'ended':(784,523),'failed':(440,330)}[kind]
    pcm=array('h')
    for hz in notes:
        for i in range(2400):
            t=i/24000
            pcm.append(round(4200*sin(pi*i/2400)**2*sin(2*pi*hz*t)))
    return pcm.tobytes()


@lru_cache(maxsize=1)
def verified_pcm():
    # Fixed text only. Keep the speech in memory, using the local Chinese voice.
    from win32com.client import Dispatch
    import numpy as np
    voice,stream=Dispatch('SAPI.SpVoice'),Dispatch('SAPI.SpMemoryStream')
    voices=[v for v in voice.GetVoices() if '804' in v.GetAttribute('Language').lower().split(';')]
    if not voices:
        raise RuntimeError('Chinese speech voice unavailable')
    voice.Voice=voices[0]
    voice.Rate=2
    stream.Format.Type=18
    voice.AudioOutputStream=stream
    voice.Speak('验证通过，开始读取。')
    pcm=np.frombuffer(bytes(stream.GetData()),dtype='<i2')
    return np.interp(np.arange(0,len(pcm),2/3),np.arange(len(pcm)),pcm).astype('<i2').tobytes()


def play_local(owner,pcm):
    from qwen_live import fmt
    sink=QAudioSink(fmt(24000),owner)
    device=QBuffer(sink)
    device.setData(pcm)
    device.open(QIODevice.ReadOnly)
    sink.start(device)
    # Retain the Python wrappers until the device has drained.
    cleanup=QTimer(sink,singleShot=True)
    cleanup.timeout.connect(sink.deleteLater)
    cleanup.start(round(len(pcm)/48)+500)


def glyph(p,mode,t,color):
    ink=QColor(color)
    p.setPen(QPen(ink,2.6,Qt.SolidLine,Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    if mode=='connecting':
        p.drawArc(-11,-11,22,22,int(t*260*16),235*16)
    elif mode=='muted':
        p.drawRoundedRect(-4,-11,8,14,4,4)
        p.drawLine(-10,-10,10,10)
        p.drawLine(0,6,0,11)
    elif mode=='thinking':
        p.setPen(Qt.NoPen)
        for i in range(3):
            ink.setAlphaF(.35+.65*(1+sin(t*6-i*1.5))/2)
            p.setBrush(ink)
            p.drawEllipse(QPointF((i-1)*8,0),2.7,2.7)
    elif mode=='listening':
        p.setBrush(ink)
        p.drawEllipse(QPointF(),3,3)
        p.setBrush(Qt.NoBrush)
        r=9+2*sin(t*3)
        p.drawEllipse(QPointF(),r,r)
    else:
        for i in range(-2,3):
            h=3+(9-abs(i)*2)*(.5+.5*cos(t*10-i*(1.6 if mode=='speaking' else .55)))
            p.drawLine(QPointF(i*5,-h),QPointF(i*5,h))


class VoiceBadge(QWidget):
    def __init__(self,parent):
        super().__init__(parent)
        self.setFixedSize(36,36)
        self.mode=''
        self.phase=0.
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.hide()

    def tick(self):
        if not self.window().isMinimized():
            self.phase+=.05
            self.update()

    def showEvent(self,e):
        self.timer.start(50)
        super().showEvent(e)

    def hideEvent(self,e):
        self.timer.stop()
        super().hideEvent(e)

    def set_mode(self,mode):
        if mode!=self.mode:
            self.mode=mode
            self.setAccessibleName(LABELS.get(mode,''))
            self.setToolTip(self.accessibleName())
            self.setVisible(bool(mode))
            self.update()

    def paintEvent(self,e):
        if self.mode:
            p=QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.translate(18,18)
            glyph(p,self.mode,self.phase,COLORS[self.mode])
            p.end()
