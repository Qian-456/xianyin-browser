"""Synthetic DOM and native messaging round trip, with no browser profile or registry changes."""
import json,struct,sys,os
os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS','--disable-gpu')
from unittest.mock import patch
from PySide6.QtCore import QUrl,QEventLoop,QTimer,QProcess
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtWebEngineWidgets import QWebEngineView
import navigation as nav
import chrome_reader
from pathlib import Path


def waitfor(fn):
    for _ in range(400):
        if fn():return
        loop=QEventLoop()
        QTimer.singleShot(15,loop.quit)
        loop.exec()
    raise AssertionError('timeout')


def js(expr):
    out=[]
    v.page().runJavaScript('JSON.stringify(('+expr+'))',1,out.append)
    waitfor(lambda:out)
    return json.loads(out[0])
class Panel(QWidget):
    def statusBar(self):return self
    def showMessage(self,*args):pass

if __name__=='__main__':
    app=QApplication(['test','-platform','offscreen'])
    v=QWebEngineView()
    v.resize(960,700)
    v.show()
    ready=[]
    v.loadFinished.connect(ready.append)
    v.setHtml('<h1>Title</h1><details><summary>More</summary>sample</details>'
              '<input value="private"><input type=password value="secret">'
              '<button style="display:none">Hidden</button><div role=grid tabindex=0><span role=gridcell>42</span></div>')
    waitfor(lambda:ready)
    text=js(nav.structure())
    assert 'More' in text and '42' in text and not any(x in text for x in ['private','secret','Hidden']),text
    ref=text.split('#')[1].split()[0]
    command=dict(id=ref,action='expand')
    assert js(nav.structure(command))=='dispatched_check_result'
    assert js('document.querySelector("details").open')
    assert js(nav.structure(command))=='stale'
    js('document.querySelector("summary").innerText="Changed"')
    assert 'collapse' in js(nav.structure())
    js('(()=>{document.querySelector("[role=grid]").focus();return true})()')
    text=js(nav.structure())
    assert 'left/right/up/down' in text
    key=text.split('#')[-1].split()[0]
    js('(()=>{document.activeElement.blur();return true})()')
    assert js(nav.structure(dict(id=key,action='left')))=='stale'
    panel=Panel()
    panel.w=panel
    reader=chrome_reader.ChromeReader(panel)
    import uuid
    name='XYTest'+uuid.uuid4().hex
    with patch.object(chrome_reader,'NAME',name):reader.enable(True)
    proc=QProcess()
    proc.start(sys.executable,['-B','-c','import chrome_reader;chrome_reader.NAME='+repr(name)+';import runpy;runpy.run_module("chrome_host",run_name="__main__")'])
    data=json.dumps(dict(structure=text)).encode()
    proc.write(struct.pack('=I',len(data))+data)
    waitfor(lambda:reader.text==text)
    from voice import Voice
    from unittest.mock import Mock
    voice=Mock()
    voice.cloud.notice_turn=object()
    voice.cloud.pending='inspect'
    voice.w.assistant.chrome=reader
    voice.w.assistant.desktop.busy=False
    voice.w.busy=voice.w.replan.held=voice.w.replan.plan=False
    voice.w.timer.isActive.return_value=False
    voice.cloud.sources=None
    voice.request=None
    voice.deliver=lambda cid,result:Voice.deliver(voice,cid,result)
    Voice.tool(voice,'inspect','browser_inspect','Chrome')
    assert voice.cloud.answer.call_args.args[1]['controls']==text
    voice.cloud.notice_turn=object()
    Voice.tool(voice,'stale','browser_control','Chrome #'+key+' left')
    voice.complete.assert_called_with('stale','stale')
    Voice.tool(voice,'inspect','browser_inspect','Chrome')
    Voice.tool(voice,'move','browser_control','Chrome #'+key+' left')
    voice.complete.assert_called_with('move','awaiting_chrome_confirmation')
    waitfor(lambda:proc.state()==QProcess.NotRunning)
    result=bytes(proc.readAllStandardOutput())
    assert json.loads(result[4:])['command']==dict(id=key,action='left'),result
    assert not reader.text
    reader.enable(False)
    v.close()
    v.deleteLater()
    app.processEvents()
    print('Visible structure, privacy, fresh refs, changed focus, local native host round trip OK')
