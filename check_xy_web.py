"""Standalone offscreen CLI test against a synthetic local page. No model."""
import json
import os
from unittest.mock import patch

os.environ['XY_TEST_PROFILE']='XYCommandWebTest'
from live_web import w, wait
from PySide6.QtWidgets import QMessageBox
from xy import request
from xy_session import Terminal


def main():
    events = []
    def call(path,*args):
        events.clear()
        res = request(path.split('.')+list(args),w,events.append)
        assert res['status'] in ('requested','ok'),res
        for _ in range(100):
            wait(25)
            if not getattr(w,'cli_pending',None):
                return events[-1] if events else res
        raise AssertionError(path)
    wait(650)
    chat = w.assistant
    chat.quick.setChecked(True)
    chat.entry.setText('2027-01-01 7天后')
    chat.send()
    assert '2027-01-08' in chat.log.toPlainText(),chat.log.toPlainText()[-120:]
    with patch('xy_chrome.launch',return_value=dict(status='requested')) as launch:
        chat.entry.setText('打开邮箱然后发送邮件')
        chat.send()
        assert chat.entry.text()
        launch.assert_not_called()
        chat.entry.setText('打开邮箱')
        chat.send()
        chat.send()
        launch.assert_called_once_with('https://mail.google.com/')
    chat.quick.setChecked(False)
    w.pages.lookup.click()
    finder = w.xy_finder
    assert finder.isVisible()
    finder.query.setText('冻结首行')
    assert 'xy.cmd office sheet xlsx freeze' in finder.details.toPlainText()
    finder.query.setText('xyz987654')
    assert not finder.copy.isEnabled()
    finder.query.setText('圈出按钮')
    assert finder.go.isEnabled()
    finder.query.setText('assistant.chrome.talk')
    assert not finder.go.isEnabled()
    finder.query.setText('assistant.calc.date')
    with patch('xy_picker.arguments',return_value=None),patch('xy.request') as action:
        finder.go.click()
        action.assert_not_called()
    with patch('xy_picker.arguments',return_value=['assistant','calc','date','--text=2027-01-01 +7']):
        finder.go.click()
        for _ in range(50):
            wait(30)
            if not finder.running:
                break
        assert '2027-01-08' in finder.details.toPlainText()
    finder.query.clear()
    from xy_catalog import COMMANDS
    assert finder.results.count()==len(COMMANDS)
    finder.close()
    w.web.setHtml('<h1>Report</h1><input type="search" aria-label="City">'
                  '<select aria-label="Color"><option>Red</option><option>Blue</option></select>'
                  '<a href="https://example.com/">Example</a>')
    wait(700)
    with patch('xy_session.emit') as output:
        terminal = Terminal(w)
        terminal.line.emit('["web","form","list"]')
        wait(50)
        assert output.call_args.args[0]['path']=='web.form'
        terminal.accept('["assistant","calc","date","--text","2027-01-01 +7"]')
        terminal.running.result(timeout=3)
        assert output.call_args.args[0]['date']=='2027-01-08'
        terminal.pool.shutdown()
    assert call('web.search.results','--query','example')['data']==[
        {'title':'Example','url':'https://example.com/'}]
    assert 'Report' in call('web.page.extract','--query','report')['data']
    assert call('web.page.verify','--text','missing')['status']=='unverified'
    assert call('web.page.verify','--text','Report')['status']=='verified'
    from live_web import js
    from xy_guide import Guide
    js(w.web,"document.body.insertAdjacentHTML('afterbegin','<button type=button onclick=\"this.innerText=123\">Go</button>')")
    wait(80)
    point = call('web.element.locate','--name','Go')['data']
    for style in ('circle','arrow','highlight'):
        assert call('desktop.guide.'+style,'--x',str(point['x']),'--y',str(point['y']),
                    '--text','Go')['status']=='ok'
        overlay = w.findChild(Guide)
        assert overlay and not overlay.grab().isNull()
    assert call('desktop.guide.clear')['status']=='ok'
    assert not w.findChild(Guide)
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.No):
        assert call('web.element.click','--name','Go')['status']=='unverified'
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Yes):
        assert call('web.element.click','--name','Go')['status']=='observed'
    assert call('web.page.wait','--text','123')['status']=='verified'
    assert 'Example' in call('web.link.enumerate')['data']
    assert 'City' in call('web.form.filters')['data']
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.No):
        assert call('web.form.fill','--field','City','--value','Rome')['status']=='unverified'
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Yes):
        assert call('web.form.fill','--field','City','--value','Paris')['status']=='verified'
        assert call('web.form.select','--field','Color','--value','Blue')['status']=='verified'
        fields = json.dumps({'City':'London','Color':'Red'})
        assert call('web.form.batch','--fields',fields)['status']=='verified'
        assert call('web.form.verify','--fields',fields)['status']=='verified'
    events.clear()
    request(['web','form','verify','--fields',fields],w,events.append)
    assert request(['web','tab','new'],w)['reason']=='busy'
    request(['assistant','voice','interrupt'],w)
    wait(650)
    assert len(events)==1 and events[0]['status']=='unverified',events
    events.clear()
    request(['web','form','verify','--fields',fields],w,events.append)
    w.pages.add()
    wait(550)
    assert not any(e.get('status')=='verified' for e in events)
    w.assistant.interrupt()
    assert call('web.tab.switch','--index','1')['current']==1
    assert call('web.tab.close','--index','2')['count']==1
    assert request(['web','tab','close','--index','3'],w)['status']=='error'
    print('CLI web OK: listing, links, fields, deny, fill, select, batch, verify, interrupt, stale view, tabs')


if __name__=='__main__':
    try:
        main()
    finally:
        w.shutdown()
