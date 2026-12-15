"""Two independent real model calls, no action execution. Credentials only from env."""
from concurrent.futures import ThreadPoolExecutor
import json, os, time, urllib.request
from bench_first_tool import until, connect, endpoint, session
from todo_lane import Ticket, TodoLane

steps={'search','price','rating','weight','delivery','warranty','compare','sources'}
goals=[
    ('打开必应搜索便携显示器，比较价格和评分并给来源，不要购买。',{'search','price','rating','compare','sources'}),
    ('打开必应搜索旅行背包，比较自重和保修期，附来源。',{'search','weight','warranty','compare','sources'}),
    ('打开必应搜索花店，比较价格和配送时间，不下单。',{'search','price','delivery','compare'}),
    ('打开必应搜索蓝牙耳机，对比评分、重量和价格，附上来源。',{'search','price','rating','weight','compare','sources'})]

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def todo(model,goal,start):
    prompt='只输出 JSON {"todo":["search",...] }，列出用户要求的只读核验项。可选 search 搜索、price 价格、rating 评分、weight 重量、delivery 配送、warranty 保修、compare 对比、sources 附来源。不要添加未要求的核验项。'
    body=dict(model=model,max_tokens=96,temperature=0,enable_thinking=False,
              response_format={'type':'json_object'},messages=[dict(role='system',content=prompt),dict(role='user',content=goal)])
    req=urllib.request.Request('https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions',
        data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+os.environ['DASHSCOPE_API_KEY'],'Content-Type':'application/json'})
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect)
    try:
        with client.open(req,timeout=6) as res:data=json.load(res)
        values=json.loads(data['choices'][0]['message']['content'])['todo']
        return values,round((time.perf_counter()-start)*1000),data['usage']['total_tokens']
    except Exception as e:
        return [],round((time.perf_counter()-start)*1000),type(e).__name__

def run(pool,model,i):
    goal,expected=goals[i]
    lane=TodoLane()
    tick=Ticket(str(i),1,1)
    lane.reset(tick)
    token=lane.request()
    with connect(endpoint(''),additional_headers={'Authorization':'Bearer '+os.environ['DASHSCOPE_API_KEY']},
                 proxy=None,open_timeout=10,close_timeout=.3) as ws:
        def send(t,**kw):ws.send(json.dumps(dict(type=t,**kw)))
        until(ws,'session.created')
        config=session()
        config.pop('audio',None)
        config.update(modalities=['text'],turn_detection=None)
        send('session.update',session=config)
        until(ws,'session.updated')
        start=time.perf_counter()
        send('conversation.item.create',item=dict(type='message',role='user',content=[dict(type='input_text',text=goal)]))
        send('response.create')
        job=pool.submit(todo,model,goal,start) if model else None
        reply=until(ws,'response.done')['response']
        first=round((time.perf_counter()-start)*1000)
        calls=[x for x in reply['output'] if x.get('type')=='function_call']
        ok=bool(calls and calls[0]['name']=='browser_open' and json.loads(calls[0]['arguments']).get('target'))
        result=dict(case=i,model=model or 'solo',first_ms=first,open=ok,rt_tokens=reply['usage']['total_tokens'])
    # The measured tool-dispatch boundary is above. Join only to collect benchmark data.
    if job:
        values,latency,tokens=job.result()
        valid=lane.merge(token,values,steps)
        result.update(todo_ms=latency,tokens=tokens,exact=valid and set(lane.pending)==expected,ready=latency<=first)
    print(json.dumps(result),flush=True)

if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=1) as pool:
        modes=['','qwen-flash','qwen-plus']
        for i in range(len(goals)):
            n=i%3
            for model in modes[n:]+modes[:n]:run(pool,model,i)
