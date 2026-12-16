"""Paid, explicit opt-in. Fresh Qt connection per text request, no real mic or history."""
import os
import sys
import json
import time
from datetime import datetime
from types import SimpleNamespace
from PySide6.QtCore import QTimer, QSettings, QUrl
from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QLabel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from qwen_live import Live, MODEL
from planning_model import api_key
from voice import Voice
from web_actions import target

TASKS = [
    '打开 https://example.com',
    '必应 搜索 Qt QTimer',
    '请用 local_calc 计算日期 2027-01-01 +7',
    '打开 https://example.com 并查找 Example Domain 标题',
    '用 local_calc 分别调用两次计算日期 2027-01-01 +7 和日期 2027-01-01 +8',
]


class Trial(Live):
    def start_trial(self, case, arm):
        self.case = case
        self.row = dict(case=case, arm=arm, start=datetime.now().isoformat(), model=MODEL,
                        actions=[], tokens=[], early=False)
        self.finished = False
        self.page = QWebEnginePage(profile,self)
        self.page.loadFinished.connect(self.loaded)
        self.window = w = QWidget()
        w.web = self.page
        w.gen = 0
        w.replan = SimpleNamespace(plan=None,held=False)
        w.assistant = SimpleNamespace(demo=QUrl())
        w.busy = False
        w.timer = QTimer(w)
        self.voice = Voice(w,QPushButton(w),QLabel(w))
        self.voice.cloud = self
        self.navigate.connect(self.visit)
        self.tool.connect(self.calc)
        self.read.connect(lambda _:self.finish('confirmation'))
        self.ended.connect(lambda _:self.finish('closed'))
        self.limit = QTimer(self)
        self.limit.setSingleShot(True)
        self.limit.timeout.connect(lambda:self.finish('timeout'))
        self.limit.start(15000)
        self.open(workspace,key,direct=direct)

    def ms(self):
        return round((time.perf_counter()-self.begin)*1000,3)

    def handle_event(self,e):
        t = e['type']
        if self.finished:
            return
        if t == 'session.updated':
            self.guard.stop()
            self.active = True
            self.begin = time.perf_counter()
            self.send('conversation.item.create',item=dict(type='message',role='user',
                      content=[dict(type='input_text',text=TASKS[self.case])]))
            self.send('response.create')
            return
        if t == 'response.function_call_arguments.done':
            self.row.setdefault('args',self.ms())
        if t == 'response.done':
            r = e['response']
            self.row.setdefault('done',self.ms())
            self.row['tokens'].append(r.get('usage'))
            if not any(i.get('type')=='function_call' for i in r.get('output',[])):
                return self.finish('no_call')
        if t != 'response.audio.delta':
            super().handle_event(e)

    def mark(self):
        if not self.row['actions']:
            self.row['early'] = 'done' not in self.row
        self.row['actions'].append(self.ms())

    def calc(self,cid,name,value):
        if name != 'local_calc' or self.case not in (2,4):
            return self.finish('unexpected')
        self.mark()
        self.voice.tool(cid,name,value)

    def visit(self,cid,value):
        url = target(value,None)
        if not url or self.case not in (0,1,3):
            return self.finish('unexpected')
        if self.case == 1:
            if url.host()!='www.bing.com' or url.path()!='/search' or 'Qt QTimer' not in url.query():
                return self.finish('target')
        elif url.toString().rstrip('/') != 'https://example.com':
            return self.finish('target')
        self.mark()
        self.voice.navigate(cid,value)

    def loaded(self,ok):
        if self.finished:
            return
        self.row['load'] = self.ms()
        if not ok:
            return self.finish('load_failed')
        js = "!!document.querySelector('#b_results .b_algo')" if self.case==1 else (
            "document.title==='Example Domain' && document.body.innerText.includes('documentation examples')")
        if self.case == 0:
            js = "location.hostname==='example.com' && document.title==='Example Domain'"
        self.page.runJavaScript(js,lambda valid:self.finish('ok' if valid else 'unverified'))

    def answer(self,cid,result):
        if self.case not in (2,4):
            return self.finish('denied')
        n = len(self.row['actions'])
        if result.get('date') != ('2027-01-08' if n==1 else '2027-01-09'):
            return self.finish('wrong')
        if self.case==4 and n==1:
            return super().answer(cid,result)
        self.correct = True
        if not self.stream or self.stream.done:
            self.finish('ok')

    def receive(self,s):
        super().receive(s)
        if getattr(self,'correct',False) and self.stream and self.stream.done:
            self.finish('ok')

    def finish(self,status):
        if self.finished:
            return
        self.finished = True
        self.row.update(status=status,end=datetime.now().isoformat(),
                        total=self.ms() if hasattr(self,'begin') else None)
        print(json.dumps(self.row),flush=True)
        self.limit.stop()
        self.voice.clear()
        self.close()
        self.window.deleteLater()
        self.deleteLater()
        QTimer.singleShot(20,run_next)


def run_next():
    global current
    if not runs:
        return app.quit()
    case, arm = runs.pop(0)
    os.environ['XIANYIN_STREAM_TOOLS'] = str(int(arm=='B'))
    current = Trial()
    current.start_trial(case,arm)


if __name__ == '__main__' and sys.argv[1:] == ['--paid']:
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    profile = QWebEngineProfile(app)
    settings = QSettings('BrowserAssistantDemo','Voice')
    key = api_key('',settings.value('dashscopeConfig',''))
    workspace = settings.value('workspace',os.getenv('DASHSCOPE_WORKSPACE_ID',''))
    direct = settings.value('qwenDirect',False,type=bool)
    runs = [(i,a) for j in range(10) for i in range(5) for a in ('AB' if j%2==0 else 'BA')]
    QTimer.singleShot(0,run_next)
    app.exec()
