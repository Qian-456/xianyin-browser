"""Run python -B -m evaluation.guide_lab on Windows. Only our own fixture is observed."""
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path


LABELS = ['导出视频', '保存副本', '设置', '添加字幕', '关键帧', '剪辑',
          'Export', 'Preview', '下载', '下载', '帮助中心', '搜索']
OUT = Path('output/guide-lab')


def fixture(scale):
    from PySide6.QtWidgets import QApplication, QWidget, QPushButton
    from PySide6.QtCore import Qt, QTimer
    app = QApplication([])
    w = QWidget()
    w.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnBottomHint |
                     Qt.WindowDoesNotAcceptFocus | Qt.Tool)
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.resize(580, 310)
    labels = LABELS.copy()
    random.Random(scale).shuffle(labels)
    buttons = []
    for i, label in enumerate(labels):
        b = QPushButton('⚙' if label=='设置' else label, w)
        b.setAccessibleName(label)
        b.setGeometry(15+185*(i%3), 12+74*(i//3), 164, 55)
        b.setStyleSheet(f'font: {scale}px "Microsoft YaHei"; color:#172234;'
                        'background:white;border:1px solid #97a8b9;border-radius:6px')
        buttons.append(b)
    w.closeEvent = lambda event: (event.accept(),app.quit())[-1]
    w.show()
    def ready():
        ratio = w.devicePixelRatioF()
        boxes = [[b.accessibleName(), [round(k*ratio) for k in b.geometry().getRect()]] for b in buttons]
        print(json.dumps([os.getpid(), int(w.winId()), boxes]), flush=True)
    QTimer.singleShot(500, ready)
    QTimer.singleShot(60000, app.quit)
    app.exec()


def point(rows, label):
    choices = [xy for text, xy in rows if text.casefold()==label.casefold()]
    return choices[0] if len(choices)==1 else None


def controls(api, hwnd, origin):
    root = api.iuia.ElementFromHandle(hwnd)
    children = root.FindAll(4, api.iuia.CreatePropertyCondition(30003, 50000))
    rows = []
    for i in range(children.Length):
        node = children.GetElement(i)
        if node.CurrentIsOffscreen or not node.CurrentIsEnabled or node.CurrentIsPassword:
            continue
        r = node.CurrentBoundingRectangle
        rows.append((node.CurrentName, ((r.left+r.right)//2-origin[0],
                                        (r.top+r.bottom)//2-origin[1])))
    return rows


def pixels(engine, image):
    import numpy as np
    result, _ = engine(np.asarray(image.convert('RGB'))[:,:,::-1].copy())
    rows = []
    for quad, text, score in result or []:
        if score >= .85:
            xy = tuple(round(sum(axis)/4) for axis in zip(*quad))
            rows.append((text.replace(' ',''), xy))
    return rows


def grade(rows, boxes):
    results = {}
    for label in dict.fromkeys([*LABELS, '发布']):
        truth = [r for name,r in boxes if name==label]
        hit = point(rows, label)
        if len(truth)!=1:
            results[label] = 'false_point' if hit else 'reject'
        elif not hit:
            results[label] = 'miss'
        else:
            x,y,w,h = truth[0]
            results[label] = 'hit' if x<=hit[0]<x+w and y<=hit[1]<y+h else 'wrong'
    return results


def mark(image, xy, file):
    from PIL import ImageDraw
    canvas = image.copy()
    pen = ImageDraw.Draw(canvas)
    x,y = xy
    color = '#0065ef'
    pen.ellipse((x-96,y-34,x+96,y+34),outline=color,width=4)
    pen.line((x+119,y+45,x+88,y+20),fill=color,width=4)
    pen.polygon([(x+80,y+18),(x+99,y+19),(x+89,y+33)],fill=color)
    canvas.save(file)


def measure(fn):
    start = time.perf_counter()
    value = fn()
    return value, round(1000*(time.perf_counter()-start),2)


def main():
    import ctypes
    ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
    import win32gui
    from pywinauto.uia_defines import IUIA
    from rapidocr_onnxruntime import RapidOCR
    from desktop.visual import _frame
    OUT.mkdir(exist_ok=True,parents=True)
    api, init_ui = measure(IUIA)
    engine, init_ocr = measure(lambda:RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1))
    print('init ms', init_ui, init_ocr, flush=True)
    for scale in [18,14,22,10]:
        hwnd = 0
        worker = subprocess.Popen([sys.executable,'-B','-m','evaluation.guide_lab',str(scale)],
                                  stdout=subprocess.PIPE, text=True)
        try:
            pid, hwnd, boxes = json.loads(worker.stdout.readline())
            import win32process
            assert win32process.GetWindowThreadProcessId(hwnd)[1]==pid
            x,y,right,bottom = win32gui.GetWindowRect(hwnd)
            frame, capture = measure(lambda:_frame(hwnd))
            assert frame.size==(right-x,bottom-y)
            print(scale, frame.size, 'capture ms', capture,flush=True)
            for mode, fn in [('uia',lambda:controls(api,hwnd,(x,y))),
                             ('ocr',lambda:pixels(engine,frame))]:
                rows, ms = measure(fn)
                results = grade(rows,boxes)
                print(mode, ms, results,flush=True)
                target = point(rows,'导出视频')
                if target:
                    mark(frame,target,OUT/f'{mode}-{scale}.png')
        finally:
            if worker.poll() is None and hwnd and win32gui.IsWindow(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1]==pid:
                win32gui.PostMessage(hwnd, 0x10, 0, 0)
            worker.wait(timeout=5)


if __name__=='__main__':
    if len(sys.argv)>1:
        fixture(int(sys.argv[1]))
    else:
        main()
