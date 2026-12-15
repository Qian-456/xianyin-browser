"""Explicit read-only train trial. Never runs on import. No external grading."""
import json,sys,re,time
from checked_turn import CheckedReplay
from pathlib import Path
from compact_loop import Compact,ServiceError,overlaps
from replay_plan import search_result, observe, go, guard, possible_query,public,sync_playwright,norm
def solve(browser,t,r,prior=None,checkpoint=None):
    if t['category']=='InteractionTests':raise ValueError('read-only only')
    goal=t['confirmed_task']
    loop=Compact(goal)
    url=re.search(r'https://[^\s"<>]+',goal)
    first=url[0].rstrip('.,);') if url else None
    loop.flexible=t['category']=='OM2W2' and not first and not re.search(r'only (from|use|on)|exclusively|official website|log in|my account|checkout|payment',goal,re.I)
    ctx=browser.new_context(accept_downloads=False,service_workers='block')
    def policy(route):
        if overlaps(route.request.url,loop.blocked):return route.abort()
        return guard(route)
    ctx.route('**/*',policy)
    p=ctx.new_page();p.set_default_timeout(1500)
    def perform(kind,value):
        if kind=='search':
            if not possible_query(value):return ('https://www.bing.com/search','restricted','',[])
            state,(text,items)=search_result(p,value,r['loads'])
            return 'https://www.bing.com/search',state,text,items
        if not public.public_url(value):return value,'restricted','',[]
        state=go(p,value,r['loads'])
        if state!='loaded':return value,state,'',[]
        text,links=observe(p,state,False,goal)
        return p.url,state,text,[(u,l) for u,l in links if public.public_url(u)]
    def recorded(kind,value):
        start=time.monotonic()
        result=perform(kind,value)
        url,state,text,items=result
        r.setdefault('observations',[]).append(dict(action=kind,value=value,url=url,status=state,
            text=text if state=='loaded' else '',links=items if state=='loaded' else [],seconds=round(time.monotonic()-start,3)))
        if kind=='read':loop.visited.add(value)
        if checkpoint:
            checkpoint(dict(r,events=loop.events,stop='in_progress'))
        print(r['pos'],kind,state,len(items),flush=True)
        return result
    try:
        if prior:
            assert prior['id']==t['task_id'] and not first
            r['resumed']=True
            for obs in prior['observations']:
                if obs['action']=='search':loop.queries.add(obs['value'].strip().casefold())
                loop.note(obs['action'],obs['url'],obs['status'],obs['text'],obs['links'])
                if obs['action']=='read':loop.visited.add(obs['value'])
            for event in reversed(prior.get('events',[])):
                if event['stage']=='plan' and isinstance(event.get('output'),dict):
                    loop.todo=event['output'].get('todo',[])[:5]
                    break
        elif not first:
            rt=CheckedReplay('qwen')
            r['calls']=[]
            try:
                rt.setup('For the public read-only research request, call search once with concise relevant terms. Never attempt login or writes. Do not answer the task.')
                pick=rt.turn(goal,r['calls'],False)
                r['first_action']=pick
            finally:rt.close()
            if pick.get('search') and possible_query(pick['search']):
                loop.queries.add(pick['search'].strip().casefold())
                loop.note('search',*recorded('search',pick['search']))
        r['result']=loop.run(recorded,first=first)
        if 'answer' in t:
            r['match']=r['result']['status']=='candidate' and norm(r['result']['answer'])==norm(t['answer'])
    finally:
        ctx.close()
        r['stop']=loop.stop
        r['events']=loop.events
        for e in r['events']:e['input']['task']='<TASK_FROM_LOCAL_SPLIT>'
if __name__=='__main__':
    root=Path(sys.argv[1]).resolve()
    sys.path.append(str(root))
    from split_v1 import subset
    tasks=subset()
    names=['private-unlimited','private-unlimited-resume','private-unlimited-recover']
    level=2 if '--recover' in sys.argv else int('--resume' in sys.argv)
    folder=root/names[level];folder.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge')
        for n in map(int,[arg for arg in sys.argv[2:] if arg not in ('--resume','--recover')]):
            if not 1<=n<=len(tasks):raise ValueError('invalid index')
            t=tasks[n-1];dest=folder/(t['task_id']+'.json')
            if dest.exists():continue
            start=time.monotonic()
            r=dict(pos=n,id=t['task_id'],model='qwen-plus',initial='qwen3.8-omni-flash-realtime',started=time.time(),loads=[])
            prior=None
            for name in names[:level]:
                src=root/name/dest.name
                if not src.exists():src=src.with_suffix('.failed')
                part=json.loads(src.read_text('utf8'))
                if part['id']!=t['task_id'] or part.get('stop')=='user_required' and name!=names[0]:
                    raise ValueError('check prior run')
                if prior is None:prior=dict(id=part['id'],observations=[],events=[])
                for key in ('observations','events'):prior[key].extend(part.get(key,[]))
            def save(data,target):
                data=dict(data,seconds=round(time.monotonic()-start,3))
                payload=json.dumps(data,ensure_ascii=False).replace(json.dumps(t['confirmed_task'],ensure_ascii=False)[1:-1],'<TASK_FROM_LOCAL_SPLIT>')
                tmp=target.with_suffix('.tmp')
                tmp.write_text(payload,encoding='utf8')
                tmp.replace(target)
            checkpoint=dest.with_suffix('.partial')
            try:solve(browser,t,r,prior,lambda data:save(data,checkpoint))
            except Exception as ex:
                r['error']=type(ex).__name__
                raise
            finally:
                r['seconds']=round(time.monotonic()-start,3)
                save(r,dest.with_suffix('.failed' if r.get('error') else '.json'))
                checkpoint.unlink(missing_ok=True)
                print(n,r.get('stop'),r.get('match','review'),r['seconds'],flush=True)
        browser.close()
