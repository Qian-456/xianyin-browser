"""Synthetic local tabs only. No user profile, remote pages or external browser."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def main():
    os.environ['XY_TEST_PROFILE']='XYCloseTabCheck'
    from live_web import w,wait
    from PySide6.QtCore import QUrl
    from PySide6.QtWidgets import QInputDialog
    from desktop import tab_close as tabs
    d = w.assistant.desktop
    pages = w.pages
    try:
        wait(500)
        with TemporaryDirectory() as temp, patch.object(d,'confirm',return_value=True) as confirm:
            d.cost_file = Path(temp)/'ops.jsonl'
            def add(title):
                p = Path(temp)/(title+'.html')
                p.write_text('<title>'+title+'</title>',encoding='utf8')
                return pages.add(QUrl.fromLocalFile(str(p)))
            def send(s):
                w.assistant.run(s)
                wait(220)
            for s in ('不要关闭当前页','关闭 Chrome','退出 WPS','关闭WPS窗口','关闭页面吗','关闭当前页？'):
                assert tabs.parse(s) is None
            a = add('Alpha')
            b = add('Beta')
            c = add('Beta')
            for _ in range(80):
                wait(60)
                if c.title()==b.title()=='Beta' and a.title()=='Alpha':
                    break
            assert c.title()==b.title()=='Beta'
            with patch.object(QInputDialog,'getItem',return_value=('',False)) as choose:
                send('关闭弦音里标题为“Beta”的标签页')
                choose.assert_called_once()
                assert pages.strip.count()==4
                choose.return_value=(choose.call_args.args[3][0],True)
                send('关闭标题为“Beta”的标签页')
            assert pages.strip.count()==3 and pages.stack.widget(2)==c and pages.stack.widget(1)==a
            confirm.return_value=False
            send('关闭当前页面')
            assert pages.strip.count()==3
            confirm.return_value=True
            send('关闭第2个标签页')
            assert pages.strip.count()==2 and pages.stack.widget(1)==c
            send('关闭当前页面')
            assert pages.strip.count()==1
            send('关闭弦音当前标签页')
            assert pages.strip.count()==1 and '最后' in confirm.call_args.args[0]
            log=d.cost_file.read_text(encoding='utf8')
            assert 'Alpha' not in log and 'Beta' not in log
            assert [r['result'] for r in map(json.loads,log.splitlines())].count('verified')==4
            print('single tab, ambiguity, cancellation, adjacent tabs, last tab, costs OK')
            print([(r['result'],r['elapsed_ms']) for r in map(json.loads,log.splitlines())])
    finally:
        w.shutdown()


if __name__=='__main__':
    main()
