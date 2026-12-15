"""Real Realtime -> Qt fixture -> real Realtime. No mic. Only a fixture URL is permitted."""
import os,json,time,threading
from concurrent.futures import ThreadPoolExecutor
from bench_overlap import Fixture, ThreadingHTTPServer, w, wait, js, QUrl, until as spin
from bench_todo import todo, steps, TodoLane, Ticket
from bench_first_tool import connect,endpoint,session,until

target='https://offers.example.org/list'
def trial(index,delay,model,pool):
    goal='打开 '+target+' 比较表中商品的价格和评分，只用表格，分别给出最低价和最高评分的商品名称及数值，不做其他操作。'
    record=dict(i=index,delay=delay,model=model or 'solo')
    lane=TodoLane()
    ticket=Ticket(str(index),1,id(w.web))
    lane.reset(ticket)
    token=lane.request()
    headers={'Authorization':'Bearer '+os.environ['DASHSCOPE_API_KEY']}
    def ms():return round((time.perf_counter()-start)*1000)
    with connect(endpoint(''),additional_headers=headers,proxy=None,open_timeout=10,close_timeout=.3) as ws:
        def send(t,**kw):ws.send(json.dumps(dict(type=t,**kw)))
        def complete():
            send('response.create')
            return until(ws,'response.done')['response']
        until(ws,'session.created')
        cfg=session()
        cfg.pop('audio',None)
        cfg.update(modalities=['text'],turn_detection=None)
        send('session.update',session=cfg)
        until(ws,'session.updated')
        start=time.perf_counter()
        send('conversation.item.create',item=dict(type='message',role='user',content=[dict(type='input_text',text=goal)]))
        job=pool.submit(todo,model,goal,start) if model else None
        first=pool.submit(complete)
        spin(first.done)
        response=first.result()
        record['first']=ms()
        calls=[x for x in response['output'] if x.get('type')=='function_call']
        if len(calls)!=1 or calls[0]['name']!='browser_open' or target not in json.loads(calls[0]['arguments']).get('target',''):
            print(json.dumps(dict(record,ok=False,error='first_action')),flush=True);return
        # Resolve the named sample page to a fixed local fixture, never visit model-provided URLs.
        voice=w.voice.voice
        delivered={}
        voice.deliver=lambda cid,d:delivered.update(d)
        url=f'http://127.0.0.1:{server.server_port}/list/{delay}/{index}/{model}'
        voice.begin(calls[0]['call_id'])
        record['dispatch']=ms()
        voice.go(QUrl(url))
        spin(lambda:bool(delivered))
        if delivered.get('status')!='loaded' or w.web.url().toString()!=url or id(w.web)!=ticket.tab:
            lane.reset(None)
            print(json.dumps(dict(record,ok=False,error='observation')),flush=True);return
        rows=js(w.web,'[...document.querySelectorAll("tr")].map(t=>[...t.cells].map(c=>c.innerText))')
        record['observed']=ms()
        obs=dict(status='loaded',columns=['name','price','rating'],rows=rows)
        if job and job.done():
            hints,latency,tokens=job.result()
            if lane.merge(token,hints,steps) and set(lane.pending)=={'price','rating','compare'}:
                obs['checklist']=lane.pending
        record['used']='checklist' in obs
        lane.reset(None)
        send('conversation.item.create',item=dict(type='function_call_output',call_id=calls[0]['call_id'],output=json.dumps(obs)))
        last=pool.submit(complete)
        spin(last.done)
        reply=last.result()
        record['end']=ms()
        body=''.join(c.get('text','') for x in reply['output'] for c in x.get('content',[]))
        import re
        ok=bool(re.search(r'Oak.{0,24}96|96.{0,24}Oak',body,re.S|re.I) and
                re.search(r'Maple.{0,24}4\.8|4\.8.{0,24}Maple',body,re.S|re.I))
        record.update(ok=ok,rt=sum(r['usage']['total_tokens'] for r in [response,reply]),
                      browser=record['observed']-record['dispatch'],answer=record['end']-record['observed'])
    if job:
        hints,latency,tokens=job.result()
        record.update(plan_ms=latency,extra=tokens)
    print(json.dumps(record),flush=True)

if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',0),Fixture)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    w.pages.add(start=False)
    wait(350)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            for i in range(6):
                for m in (['','qwen-plus'] if i%2==0 else ['qwen-plus','']):
                    trial(i,[100,1200,1200,100,100,1200][i],m,pool)
    finally:
        server.shutdown();w.shutdown();w.close()
