"""Synthetic in-page hit check. Run python -B -m evaluation.guide_web_lab."""
import json
import random
import time
from statistics import median

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView

import page_guide
from evaluation.guide_lab import LABELS, grade


def await_result(start):
    results = []
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    def finish(value):
        results.append(value)
        loop.quit()
    timer.start(5000)
    start(finish)
    if not results:
        loop.exec()
    assert results, 'callback timeout'
    return results[0]


class Probe:
    gen = 0

    def __init__(self):
        self.web = QWebEngineView()
        self.web.resize(800, 600)
        self.web.show()

    def js(self, expr, cb):
        self.web.page().runJavaScript('JSON.stringify('+expr+')',1,
                                      lambda s:cb(json.loads(s)))

    def call(self, op, target=''):
        return await_result(lambda cb:page_guide.run(self,op,target,cb,owner='cli'))


def main():
    app = QApplication(['guide','-platform','offscreen'])
    w = Probe()
    scans, shows = [], []
    for size in (18,14,22,10):
        labels = LABELS.copy()
        random.Random(size).shuffle(labels)
        boxes = []
        html = '<meta charset=utf-8>'
        for i,label in enumerate(labels):
            x,y = 15+185*(i%3),12+74*(i//3)
            boxes.append((label,[x,y,164,55]))
            html += (f'<button aria-label="{label}" style="position:fixed;left:{x}px;top:{y}px;'
                     f'width:164px;height:55px;font-size:{size}px">'
                     + ('⚙' if label=='设置' else label)+'</button>')
        def load(done):
            def loaded(ok):
                w.web.loadFinished.disconnect(loaded)
                done(ok)
            w.web.loadFinished.connect(loaded)
            w.web.setHtml(html)
        assert await_result(load)
        start = time.perf_counter()
        items = w.call('scan')['items']
        scans.append((time.perf_counter()-start)*1000)
        rows = []
        for item in items:
            key, label = item.split(' ',1)
            start = time.perf_counter()
            status = w.call('show',key)['status']
            shows.append((time.perf_counter()-start)*1000)
            if status=='ambiguous':
                assert labels.count(label)>1
                continue
            assert status=='shown',status
            xy = await_result(lambda cb:w.js(
                '(()=>{const r=document.documentElement.lastElementChild.getBoundingClientRect();'
                'return [r.x+r.width/2,r.y+r.height/2]})()',cb))
            rows.append((label,xy))
        assert w.call('show','absent')['status']=='stale'
        assert w.call('clear')['status']=='cleared'
        print(size,grade(rows,boxes))
    print('median ms scan/show',median(scans),median(shows))
    w.web.close()


if __name__=='__main__':
    main()
