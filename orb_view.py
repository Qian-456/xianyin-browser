class Orb(QPushButton):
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
        for i,h in enumerate([3,8,12,8,3]):
            h*=.83+(.48 if self.live or hot or self.busy else .18)*sin(t*3+i*1.3)
            p.drawLine(QPointF(i*6-12,-h),QPointF(i*6-12,h))
        if self.live or self.busy:
            p.setPen(QPen(QColor('#74ffdf' if self.live else '#faf3ff'),2.5,Qt.SolidLine,Qt.RoundCap))
            p.drawArc(-35,-35,70,70,int(t*90*16),1200)
        if self.live:
            p.setBrush(QColor('#64ffd9'));p.setPen(QPen(QColor('#191331'),2));p.drawEllipse(18,-29,12,12)
        p.end()


