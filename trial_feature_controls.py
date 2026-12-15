"""Exercise real Windows accessibility against synthetic controls, not a user account."""
import sys
import time
from threading import Thread
from PySide6.QtCore import QEventLoop,QTimer
from PySide6.QtWidgets import QApplication,QWidget,QTabWidget,QVBoxLayout,QPushButton,QLineEdit
from desktop.feature_run import probe
from desktop.features import Request
from desktop import native

def main():
    app=QApplication([])
    w=QWidget()
    w.setWindowTitle('弦音控件自检')
    w.resize(650,430)
    tabs=QTabWidget()
    tabs.addTab(QWidget(),'开始')
    tabs.addTab(QWidget(),'视图')
    layout=QVBoxLayout(w)
    layout.addWidget(tabs)
    edit=QLineEdit()
    edit.setAccessibleName('搜索框')
    layout.addWidget(edit)
    for _ in range(2):
        layout.addWidget(QPushButton('设置'))
    w.show()
    h=int(w.winId())
    from desktop.wps_writer import show
    show(h)
    def run(action,key,expected):
        result=[]
        def worker():
            result.extend(probe((h,native.pid(h)),Request('演示程序',action,key),lambda:False))
        t=Thread(target=worker)
        t.start()
        while t.is_alive():
            loop=QEventLoop()
            QTimer.singleShot(16,loop.quit)
            loop.exec()
        t.join()
        print(key,result,flush=True)
        assert result and result[0]==expected
    try:
        run('找到','搜索框','found')
        run('打开','设置','multiple')
        run('打开','视图','opened')
        assert tabs.currentIndex()==1
    finally:
        w.close()

if __name__=='__main__':
    main()
