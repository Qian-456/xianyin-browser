"""Transient, click-through screen annotations in Qt logical coordinates."""
from PySide6.QtCore import Qt, QPoint, QRect, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygon
from PySide6.QtWidgets import QApplication, QWidget


class Guide(QWidget):
    def __init__(self, parent, screen, point, kind, text):
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.point = point - screen.geometry().topLeft()
        self.kind = kind
        self.text = text
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(self.close)
        timer.start(10000)

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x,y = self.point.x(),self.point.y()
        p.setPen(QPen(QColor('#ff562b'),4))
        if self.kind == 'circle':
            p.drawEllipse(self.point,28,28)
        elif self.kind == 'highlight':
            p.setBrush(QColor(255,199,30,75))
            p.drawRoundedRect(QRect(x-54,y-21,108,42),8,8)
        else:
            dx = 1 if x<100 else -1
            dy = 1 if y<100 else -1
            p.drawLine(x,y,x+dx*75,y+dy*75)
            p.setBrush(QColor('#ff562b'))
            p.drawPolygon(QPolygon([self.point,QPoint(x+dx*20,y+dy*5),QPoint(x+dx*5,y+dy*20)]))
        if self.text:
            font = p.font()
            font.setPointSize(12)
            p.setFont(font)
            width = min(self.width(),p.fontMetrics().horizontalAdvance(self.text)+30,420)
            rect = QRect(max(0,min(x-width//2,self.width()-width)),
                         y+42 if y<100 else y-85,width,39)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#14334a'))
            p.drawRoundedRect(rect,9,9)
            p.setPen(Qt.white)
            p.drawText(rect,Qt.AlignCenter,p.fontMetrics().elidedText(self.text,Qt.ElideRight,width-20))
        p.end()


def show(w,kind,args):
    if kind != 'clear':
        point = QPoint(int(args['x']),int(args['y']))
        screen = QApplication.screenAt(point)
        if screen is None:
            raise ValueError('坐标不在屏幕内')
    old = w.findChild(Guide)
    if old:
        old.hide()
        old.setParent(None)
        old.deleteLater()
    if kind == 'clear':
        return dict(status='ok')
    overlay = Guide(w,screen,point,kind,args.get('text',''))
    overlay.show()
    return dict(status='ok' if overlay.isVisible() else 'unverified', seconds=10)
