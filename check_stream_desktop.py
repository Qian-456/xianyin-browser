"""Standalone offscreen desktop. Inject synthetic protocol events without a microphone."""
import json
import os
from unittest.mock import patch


def main():
    os.environ['XY_TEST_PROFILE'] = 'XYStreamingTools'
    os.environ['XIANYIN_STREAM_TOOLS'] = '1'
    from live_web import w, wait
    from local_calc import calculate
    from PySide6.QtCore import QThread
    wait(700)
    q = w.voice.q
    assert q.stream and w.voice.voice.cloud is q
    q.active = True
    sent = []
    q.send = lambda kind,**kw: sent.append((kind,kw))

    def start(cid,name,value):
        q.handle_event(dict(type='response.created',response=dict(id=cid)))
        item = dict(type='function_call',id='i'+cid,call_id=cid,name=name)
        ids = dict(response_id=cid,output_index=0)
        q.handle_event(dict(type='response.output_item.added',item=item.copy(),**ids))
        item['arguments'] = json.dumps(dict(target=value))
        q.handle_event(dict(type='response.function_call_arguments.done',item_id=item['id'],
                            call_id=cid,name=name,arguments=item['arguments'],**ids))
        return dict(type='response.done',response=dict(id=cid,output=[item]))

    with patch('local_calc.calculate', wraps=calculate) as calc:
        done = start('a','local_calc','日期 2027-01-01 +7')
        assert calc.call_count==1 and not sent
        q.handle_event(done)
        assert calc.call_count==1 and len(sent)==2
        assert '2027-01-08' in sent[0][1]['item']['output']
    sent.clear()
    calls = []
    def record(url):
        calls.append((url.host(),QThread.currentThread()==w.web.thread()))
    with patch.object(w.web,'setUrl',record):
        done = start('b','browser_open','https://example.com')
        assert calls==[('example.com',True)]
        q.cut()
        q.handle_event(done)
        q.answer('b',dict(status='loaded'))
        wait(20)
        assert not sent and not w.voice.voice.request and len(calls)==1
        start('c','browser_open','https://example.com/delete')
        assert len(calls)==1
        q.cut()
    q.close()
    w.close()
    print('PASS desktop signals, one calculation, deferred output, navigation gate, interruption')


if __name__=='__main__':
    main()
