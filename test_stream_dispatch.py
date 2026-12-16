"""Synthetic Qt events, no network or model credentials."""
import json
from collections import Counter
from PySide6.QtCore import QCoreApplication, QThread
from qwen_live import Live
from stream_dispatch import Stream


def exercise(case, arm):
    q = Live()
    q.active = True
    q.stream = Stream(q) if arm=='B' else None
    actions, sent = [], []
    q.send = lambda kind,**kw: sent.append(kind)
    def act(cid,*args):
        assert QThread.currentThread()==q.thread()
        actions.append(cid)
    q.tool.connect(act)
    q.navigate.connect(act)
    q.read.connect(act)
    def emit(t,**kw):
        q.handle_event(dict(type=t,**kw))
    def done(calls,rid='r'):
        emit('response.done',response=dict(id=rid,output=calls))
    emit('response.created',response=dict(id='r'))
    name = 'browser_open' if case in (0,1,3,7) else 'local_calc'
    if case==9:
        name='xunye_read_fields'
    value = '日期 2027-01-01 +7' if name=='local_calc' else (
        '必应 搜索 Qt QTimer' if case==1 else 'https://example.com')
    item = dict(type='function_call',id='i',name=name,call_id='one')
    ids = dict(response_id='r',output_index=0)
    emit('response.output_item.added',item=item.copy(),**ids)
    emit('response.function_call_arguments.delta',delta='{"target":',**ids)
    assert not actions
    if case==6:
        emit('input_audio_buffer.speech_started')
    item['arguments'] = '{' if case==8 else json.dumps(dict(target=value))
    def complete():
        emit('response.function_call_arguments.done',item_id='i',name=name,
             call_id='one',arguments=item['arguments'],**ids)
    if case!=10:
        complete()
    if case==5:
        complete()
    assert actions == (['one'] if arm=='B' and case not in (6,8,9,10) else [])
    calls = [item]
    if case==5:
        calls.append(item)
    if case in (3,4,7):
        calls.append(dict(item,call_id='two',id='j',name='browser_inspect' if case==3 else name))
    if case==7 and arm=='B':
        q.cut()
    if case in (3,4) and actions:
        q.answer('one',dict(status='ok'))
        assert not sent
    done(calls)
    if case==7:
        if arm=='A':
            q.cut()
        before = list(sent)
        emit('response.created',response=dict(id='new'))
        q.answer('one',dict(status='ok'))
        if arm=='B':
            done([dict(item,call_id='late')])
        assert sent==before
    elif case in (3,4):
        q.answer('one',dict(status='ok'))
    QCoreApplication.processEvents()
    if case==5:
        done(calls)
    expected = [] if case in (6,8) else ['one','two'] if case in (3,4) else ['one']
    assert len(actions)==len(set(actions))
    if arm=='B':
        assert actions==expected,(case,actions)
    return actions==expected


def test_matrix():
    app = QCoreApplication.instance() or QCoreApplication([])
    counts = Counter()
    for n in range(10):
        for case in range(11):
            for arm in ('AB' if n%2==0 else 'BA'):
                counts[arm,case] += exercise(case,arm)
    print(counts)


def test_cancel_queued():
    app = QCoreApplication.instance() or QCoreApplication([])
    q = Live()
    q.active = True
    q.stream = Stream(q)
    sent, actions = [], []
    q.send = lambda kind,**kw: sent.append(kind)
    q.tool.connect(lambda cid,*args:actions.append(cid))
    for i in range(10):
        rid = str(i)
        q.handle_event(dict(type='response.created',response=dict(id=rid)))
        first = dict(type='function_call',name='local_calc',call_id='a'+rid,
                     arguments=json.dumps(dict(target='日期 2027-01-01 +7')))
        q.handle_event(dict(type='response.done',response=dict(id=rid,
                       output=[first,dict(first,call_id='b'+rid)])))
        q.answer(first['call_id'],dict(status='ok'))
        q.cut()
        q.handle_event(dict(type='response.created',response=dict(id='next'+rid)))
        app.processEvents()
        assert actions==['a'+str(j) for j in range(i+1)]
        assert sent==['conversation.item.create']*(i+1)


if __name__=='__main__':
    test_matrix()
    test_cancel_queued()
