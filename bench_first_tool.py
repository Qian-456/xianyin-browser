"""Measure text-ready to response.done using the product's Qwen tools. No tool execution."""
import json
import time
import os
from websockets.sync.client import connect
from qwen_live import session, endpoint, MODEL

def until(ws,kind):
    while True:
        event=json.loads(ws.recv(timeout=12))
        if event['type']=='error':
            raise RuntimeError(event.get('error',{}).get('code','request_failed'))
        if event['type']==kind:return event

def sample(text):
    start=time.perf_counter()
    key=os.environ['DASHSCOPE_API_KEY']
    headers={'Authorization':'Bearer '+key}
    with connect(endpoint(''),additional_headers=headers,proxy=None,open_timeout=10,close_timeout=.3) as ws:
        def send(t,**kw):ws.send(json.dumps(dict(type=t,**kw)))
        until(ws,'session.created')
        config=session()
        config.pop('audio',None)
        config.update(modalities=['text'],turn_detection=None)
        send('session.update',session=config)
        until(ws,'session.updated')
        ready=time.perf_counter()
        send('conversation.item.create',item=dict(type='message',role='user',
             content=[dict(type='input_text',text=text)]))
        send('response.create')
        reply=until(ws,'response.done')['response']
        end=time.perf_counter()
        calls=[x for x in reply['output'] if x.get('type')=='function_call']
        tool=calls[0]['name'] if calls else 'none'
        target=''
        if tool=='browser_open':
            try:target=json.loads(calls[0]['arguments']).get('target','')
            except (ValueError,TypeError,AttributeError):pass
        usage=reply.get('usage') or {}
        return dict(setup_ms=round(1000*(ready-start)),decision_ms=round(1000*(end-ready)),
                    tool=tool,valid=bool(target and isinstance(target,str) and target.strip()),
                    inp=usage.get('input_tokens'),out=usage.get('output_tokens'))

if __name__=='__main__':
    print(MODEL,flush=True)
    for i in range(8):
        text=['打开必应','打开必应，搜索便携显示器，比较价格和评分，只看公开信息，不购买。'][i%2]
        print(json.dumps(dict(index=i,**sample(text))),flush=True)
