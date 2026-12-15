"""Explicit read-only train trial. Never runs on import. No external grading."""
import json,sys,re,time
from pathlib import Path
from compact_loop import Compact,ServiceError
from replay_plan import search_result, observe, go, guard, possible_query,public,sync_playwright,norm
def solve(browser,t,r):
    if t['category']=='InteractionTests':raise ValueError('read-only only')
    goal=t['confirmed_task']
    loop=Compact(goal)
    url=re.search(r'https://[^\s"<>]+',goal)
    first=url[0].rstrip('.,);') if url else None
    ctx=browser.new_context(accept_downloads=False,service_workers='block')
    ctx.route('**/*',guard)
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
    try:
        r['result']=loop.run(perform,first=first)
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
    folder=root/'private-compact';folder.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge')
        for n in map(int,sys.argv[2:]):
            if not 1<=n<=len(tasks):raise ValueError('invalid index')
            t=tasks[n-1];dest=folder/(t['task_id']+'.json')
            if dest.exists():continue
            start=time.monotonic()
            r=dict(pos=n,id=t['task_id'],model='qwen-plus',loads=[])
            try:solve(browser,t,r)
            except Exception as ex:
                r['error']=type(ex).__name__
                raise
            finally:
                r['seconds']=round(time.monotonic()-start,3)
                dest.with_suffix('.failed' if r.get('error') else '.json').write_text(json.dumps(r),encoding='utf8')
                print(n,r.get('stop'),r.get('match','review'),r['seconds'],flush=True)
        browser.close()
