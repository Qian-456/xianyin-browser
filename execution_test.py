"""Offline regression tests with real Chromium DOM, isolated from personal profiles."""
import json, time
from unittest.mock import patch
from types import SimpleNamespace
from PySide6.QtWidgets import QApplication,QWidget,QCheckBox,QPushButton,QLabel,QMessageBox
from PySide6.QtCore import QUrl,QEventLoop,QTimer
from PySide6.QtWebEngineCore import QWebEnginePage,QWebEngineProfile
import navigation as nav, form_controls as fc
from voice import Voice
from local_calc import calculate
from qwen_live import session,Live

def wait(ms):
    loop=QEventLoop();QTimer.singleShot(ms,loop.quit);loop.exec()
def until(fn):
    deadline=time.monotonic()+4
    while not fn() and time.monotonic()<deadline:wait(15)
    assert fn()
class Window(QWidget):
    gen=0
    busy=False
    replan=SimpleNamespace(held=False,plan=None)
    def js(self,expr,cb):
        self.web.runJavaScript('JSON.stringify(('+expr+')??null)',1,lambda x:cb(json.loads(x) if x else None))

def main():
    assert calculate('比价 松间客栈=299+9;青山酒店=276+30;云上民宿=295+5')['ranked'][0]==dict(name='云上民宿',total='300.00')
    assert calculate('比价 甲=0.1+0.2;乙=6-2;上限0.30')['excluded']==1
    for t in ['比价 甲=2;甲=3','比价 甲=-2','比价 甲=1/0','日期 9999-12-31 +1','比价 甲=20+']:
        assert calculate(t)['status']=='invalid_arguments'
    assert calculate('日期 2028-02-28 +1')['date']=='2028-02-29'
    assert calculate('间隔 2027-12-31 2028-01-01')['days']==1
    assert 'local_calc' in [x['function']['name'] for x in session()['tools']]
    app=QApplication(['offline','-platform','offscreen'])
    w=Window();profile=QWebEngineProfile(w);w.web=QWebEnginePage(profile,w);w.timer=QTimer(w)
    w.assistant=SimpleNamespace(remember=QCheckBox(),auto=QCheckBox(),
        player=SimpleNamespace(command=lambda _:False),manual=SimpleNamespace(handle=lambda *_:False))
    w.assistant.auto.setChecked(True);w.assistant.remember.setChecked(True)
    v=Voice(w,QPushButton(w),QLabel(w))
    results=[]
    v.deliver=lambda cid,r:results.append(r)
    loaded=[];w.web.loadFinished.connect(loaded.append)
    w.web.setHtml("""<a href="/a">首页</a><a href="/b">酒店</a><a href="/delete">删除</a>
    <select aria-label="房型"><option>单人</option><option>双人</option></select>
    <input type=number aria-label="人数" value=1>
    <input type=search aria-label="机场" onchange="setTimeout(()=>this.value='Bosto',240)">
    """,QUrl('https://example.org/start'))
    w.web.setVisible(True)
    until(lambda:loaded)
    assert loaded[0]
    nav.remember_link(w,(QUrl('https://example.org/hub'),w.web.url()))
    assert len(w._link_memory)==1
    raw=[[['其他','https://example.org/other'],['入口','https://example.org/start']],'','']
    dummy=SimpleNamespace(web=SimpleNamespace(url=lambda:QUrl('https://example.org/hub')),assistant=w.assistant,_link_memory=w._link_memory)
    assert nav.controls(dummy,raw)['links'].startswith('入口')
    w.assistant.remember.setChecked(False)
    assert nav.controls(dummy,raw)['links'].startswith('其他')
    def call(name,t):
        results.clear();v.tool('probe',name,t);until(lambda:results)
        return results[0]
    assert any(x['function']['name']=='browser_guide' for x in session()['tools'])
    s=call('browser_inspect','')['controls']
    assert '酒店' in s and '房型' in s and '删除' not in s
    assert call('local_calc','比价 甲=20+5')['ranked'][0]['total']=='25.00'
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Yes):
        assert call('browser_control','筛选 房型=双人，人数=2')['status']=='verified'
        assert call('browser_control','填写 机场=Boston')['status']=='value_reset'
        w.js("""setTimeout(()=>{let e=document.createElement('input');e.type='number';e.setAttribute('aria-label','票数');document.body.append(e)},260)""",lambda _:None)
        assert call('browser_control','填写 票数=3')['status']=='verified'
        bad=call('browser_control','填写 不存在=1')
        assert bad['status']=='not_applied' and 'controls' in bad
        w.assistant.auto.setChecked(False)
        assert 'controls' not in call('browser_control','填写 不存在=1')
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.No):
        assert call('browser_control','填写 人数=4')['status']=='denied'
    q=Live(w);events=[];q.active=True;q.tool.connect(v.tool)
    q.send=lambda kind,**kw:events.append((kind,kw))
    v.deliver=q.answer
    q.handle_event(dict(type='response.done',response=dict(output=[dict(type='function_call',name='local_calc',call_id='calc',arguments=json.dumps(dict(target='日期 2027-01-01 +1')))])))
    assert json.loads(events[0][1]['item']['output'])['date']=='2027-01-02'
    w.web.deleteLater();wait(30)
    print('PASS: calculator, providers, memory, summary, batch, delayed reset, recovery, privacy, denial')
if __name__=='__main__':main()
