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
