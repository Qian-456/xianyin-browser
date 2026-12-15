"""Capture only a dedicated, synthetic preview window on Windows."""
import base64
import json
import subprocess
import time
import uuid

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QLabel


def record(png_url, dest):
    app = QApplication.instance() or QApplication([])
    pix = QPixmap()
    if not pix.loadFromData(base64.b64decode(png_url.split(',')[1]),'PNG'):
        raise ValueError('invalid preview')
    title = 'XY-test-' + uuid.uuid4().hex
    window = QLabel()
    window.setWindowTitle(title)
    window.setWindowFlag(Qt.WindowType.FramelessWindowHint)
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    window.setFixedSize(pix.size())
    overview = pix.scaled(768,480,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    window.setAlignment(Qt.AlignCenter)
    window.setStyleSheet('background:white')
    window.setPixmap(overview)
    window.show()
    app.processEvents()
    start = time.perf_counter()
    try:
        proc = subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-n',
            '-f','gdigrab','-draw_mouse','0','-framerate','10','-i','title='+title,
            '-t','2','-an','-vf','scale=1024:640','-c:v','libx264',
            '-preset','ultrafast','-pix_fmt','yuv420p',str(dest)],
            creationflags=subprocess.CREATE_NO_WINDOW)
        zoom = False
        while proc.poll() is None:
            app.processEvents()
            elapsed = time.perf_counter()-start
            if zoom != (elapsed % 1.6 >= .8):
                zoom = not zoom
                window.setPixmap(pix if zoom else overview)
            if elapsed > 10:
                proc.kill()
                proc.wait()
                raise TimeoutError('recording stalled')
            time.sleep(.01)
        if proc.returncode:
            raise RuntimeError('capture failed')
    finally:
        window.close()
    seconds = time.perf_counter()-start
    meta = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'stream=codec_name,width,height,nb_frames,duration','-of','json',str(dest)]))
    return seconds,meta
