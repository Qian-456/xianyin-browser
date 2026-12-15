"""Offscreen app, synthetic files, mocked pickers/confirmation and transcription."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

def main():
    os.environ['XY_TEST_PROFILE']='XYDesktopRouting'
    from live_web import w,wait
    from desktop import office, slides, shotcut
    from desktop.service import QFileDialog
    a=w.assistant
    d=a.desktop
    def send(cmd):
        a.entry.setText(cmd)
        a.send()
        for _ in range(300):
            wait(25)
            if not d.busy:
                break
        assert not d.busy
    release=Event()
    try:
        wait(600)
        with TemporaryDirectory() as root, patch.object(d,'confirm',return_value=True):
            root=Path(root)
            for ext in ['odt','ods','pptx']:
                src=root/('example.'+ext)
                if ext=='pptx':
                    slides.create_demo(src,[('Title','Blue Harbor')])
                else:
                    office.create_sample(src)
                original=src.read_bytes()
                with patch.object(QFileDialog,'getOpenFileName',return_value=(str(src),'')):
                    send('桌面 文件')
                    assert d.file==src and 'Blue Harbor' in a.log.toPlainText()[-300:]
                send('桌面 副本 Blue Harbor => Red Bay')
                out,=root.glob('example-弦音-*.'+ext)
                from desktop.service import describe_file
                assert 'Red Bay' in describe_file(out) and original==src.read_bytes()
                print(ext,'copy verified')
            shotcut.fixture(root)
            with patch.object(QFileDialog,'getOpenFileNames',return_value=(
                    [str(root/(k+'.avi')) for k in 'CAB'],'')):
                send('桌面 拼接 2')
            project,=root.glob('弦音-*.mlt')
            clips=shotcut.inspect_timeline(project)
            assert [Path(x['source']).stem for x in clips]==list('CAB')
            assert [x['end_frame'] for x in clips]==[50,50,50]
            print('MLT creation verified')
            d.submit(lambda stop: (release.wait(3),'STALE_REPLY')[1])
            a.spoken('user','停止。')
            assert d.stop.is_set()
            release.set()
            wait(250)
            assert not d.busy and 'STALE_REPLY' not in a.log.toPlainText()
            a.spoken('user','桌面读取。')
            assert '绑定未最小化' in a.log.toPlainText()[-120:]
            print('transcript dispatch, interruption and stale reply verified')
    finally:
        release.set()
        w.shutdown()


if __name__=='__main__':
    main()
