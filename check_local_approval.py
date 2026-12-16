"""No microphone, network navigation or real desktop operations."""
import os
os.environ['XY_TEST_PROFILE']='XYInlineConfirmationTest'
from live_web import w,wait
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFrame,QPushButton,QApplication


def check():
    assistant=w.assistant
    service=assistant.desktop
    for action,expected in [('允许这一次',True),('取消',False),('打断',False)]:
        seen=[]
        def inspect():
            card=assistant.findChild(QFrame,'localApproval')
            if not card or not card.isVisible() or QApplication.activeModalWidget():
                service.cancel()
                return
            seen.append(True)
            if action=='打断':
                service.cancel()
                return
            for button in card.findChildren(QPushButton):
                if button.text()==action:
                    button.click()
                    return
            service.cancel()
        QTimer.singleShot(40,inspect)
        assert service.confirm('合成测试，仅检查按钮') is expected
        assert seen
        wait(25)
    w.web.xy_hold='challenge'
    assistant.spoken('user','我说的是完整名称')
    assert '我说的是完整名称' in assistant.log.toPlainText()
    assert w.web.xy_hold=='challenge'
    print('PASS inline accept, cancel, interrupt, visible transcript on held page')


if __name__=='__main__':
    try:
        wait(300)
        check()
    finally:
        w.shutdown()
