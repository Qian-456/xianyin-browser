"""Opt-in Windows integration. Uses a visible test browser and real WPS, no existing file."""
import sys
import time
import uuid
from pathlib import Path


def main():
    from PySide6.QtCore import QEventLoop
    from tempfile import TemporaryDirectory
    from app import QApplication, Browser, QTimer
    from PySide6.QtCore import QSettings, QStandardPaths, Qt
    from PySide6.QtTest import QTest
    from desktop.wps_writer import check_docx
    import browser_tabs,companion
    app = QApplication(['writer-trial'])
    app.setApplicationName('XYWriterTrial')
    config = TemporaryDirectory()
    def settings(*args):
        return QSettings(str(Path(config.name)/'trial.ini'),QSettings.IniFormat)
    browser_tabs.QSettings = companion.QSettings = settings
    settings().setValue('ready',True)
    settings().setValue('speak',False)
    w = Browser()
    a = w.assistant
    w.show()
    a.side.show()
    a.tabs.setCurrentIndex(0)
    a.stack.setCurrentIndex(1)
    QTest.qWait(500)
    assert a.entry.isVisible()
    service = a.desktop
    suffix = uuid.uuid4().hex[:6]
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation))/'弦音'
    def send(command,expect):
        old = len(a.log.toPlainText())
        a.entry.setText(command)
        assert a.entry.text()==command
        start = time.perf_counter()
        QTest.keyClick(a.entry,Qt.Key_Return)
        while service.busy and time.perf_counter()-start<35:
            loop = QEventLoop()
            QTimer.singleShot(12,loop.quit)
            loop.exec()
        result = a.log.toPlainText()[old:]
        print(expect,round((time.perf_counter()-start)*1000),'ms',result[-135:],flush=True)
        assert not service.busy and expect in result.split('弦音\n')[-1] and a.entry.text()==''
    try:
        first = '周会纪要'
        second = '周五下午三点，核对本周销售数据。'
        title = '弦音周会纪要-'+suffix
        send('帮我打开 WPS 文字','已打开 WPS 文字')
        send('然后新建一个空白文档','新建文档')
        send('写入“'+first+'”','写入 4 字')
        send('追加一行“'+second+'”','追加')
        send('保存为'+title,'已保存并核对正文')
        dest = folder/(title+'.docx')
        assert check_docx(dest,first+'\r'+second)
        if '--preview' in sys.argv:
            # Target only the test document's child window, never the desktop.
            import win32gui, win32ui
            from desktop import native
            from desktop.wps_writer import visible_root
            def target():
                doc = service.writer.doc
                assert Path(doc.FullName)==dest and visible_root(doc)==service.writer.hwnd
                return int(doc.ActiveWindow.Hwnd)
            h = service.pool.submit(target).result(5)
            assert native.cls(h)=='_WwB' and native.u.IsWindowVisible(h)
            QTest.qWait(400)
            l,t,r,b = win32gui.GetClientRect(h)
            dc = win32gui.GetDC(h)
            src = win32ui.CreateDCFromHandle(dc)
            mem = src.CreateCompatibleDC()
            bmp = win32ui.CreateBitmap()
            try:
                bmp.CreateCompatibleBitmap(src,r,b)
                mem.SelectObject(bmp)
                assert native.u.PrintWindow(h,mem.GetSafeHdc(),3)
                from PySide6.QtGui import QImage
                pixels = bmp.GetBitmapBits(True)
                img = QImage(pixels,r,b,QImage.Format_RGB32)
                assert img.save(str(folder/(title+'-正文.png')))
                assert a.grab().save(str(folder/(title+'-指令.png')))
                print('preview',r,b,flush=True)
            finally:
                mem.DeleteDC()
                win32gui.DeleteObject(bmp.GetHandle())
                win32gui.ReleaseDC(h,dc)
        original = dest.read_bytes()
        send('保存为'+title,'已有同名文件')
        assert original==dest.read_bytes()
        send('写入“不要覆盖原文”','已有内容')
        title = '弦音工作计划-'+suffix
        body = '本周工作计划：先核对销售数据，再整理客户反馈。'
        send(f'打开WPS，然后新建一份文档，写入“{body}”，保存为{title}','已保存并核对正文')
        assert check_docx(folder/(title+'.docx'),body)
        title = '弦音长文本-'+suffix
        long_text = '今天要完成客户回访。'*100
        assert len(long_text)==1000
        send(f'用 WPS 新建一个文档，写入“{long_text}”，保存为{title}','写入 1000 字')
        assert check_docx(folder/(title+'.docx'),long_text)
        print('PASS',suffix,flush=True)
    finally:
        w.shutdown()
        w.close()
        config.cleanup()


if __name__=='__main__' and '--run' in sys.argv:
    main()
