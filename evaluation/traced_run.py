"""Instrument frozen comparison without changing prompt, action or scoring policies."""
import hashlib,json,sys,time,threading,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import compare_todo as ab
from ab_report import build
from replay_plan import order
here=Path(__file__).resolve().parent
ab.base=Path(sys.argv[1]).resolve()
sys.path.append(str(ab.base))
from split_v1 import subset
ab.tasks=subset()
assert len(ab.tasks)==len({t['task_id'] for t in ab.tasks})==75
files=[here/name for name in ('compare_todo.py','replay_plan.py','pilot.py','checked_turn.py','channel.py','form_retry.py')]+[here.parent/name for name in ('public_queries.py','replanner.py','page_evidence.py','todo_lane.py')]
ab.version=hashlib.sha256(b''.join(p.read_bytes() for p in files)).hexdigest()[:16]
for arm in ('solo','plus'):
    folder=ab.base/('private-ab-'+arm)
    for p in folder.glob('*.json'):
        assert json.loads(p.read_text())['version']==ab.version,'frozen version changed'
    (folder/'events').mkdir(parents=True,exist_ok=True)
local=threading.local()
event_lock=threading.Lock()
lookup={t['confirmed_task']:t['task_id'] for t in ab.tasks}
def save(path,task,kind,obj):
    text=json.dumps({'ts':time.time(),'event':kind,'data':obj},ensure_ascii=False)
    text=text.replace(json.dumps(task,ensure_ascii=False)[1:-1],'<TASK_FROM_LOCAL_SPLIT>')
    text=re.sub(r'(?:sk-[a-zA-Z0-9_-]{16,}|Bearer [a-zA-Z0-9._-]{12,})','<REDACTED>',text)
    with event_lock, path.open('a',encoding='utf8') as stream:stream.write(text+'\n')
def path_for(arm,uid):
    return ab.base/('private-ab-'+arm)/'events'/(uid+'.jsonl')
class Trace(ab.Executor):
    def send(self,t,**kw):
        save(local.path,local.task,t,kw)
        return super().send(t,**kw)
    def until(self,t):
        data=super().until(t)
        if t=='response.done':
            r=data['response']
            save(local.path,local.task,t,{k:r.get(k) for k in ('status','output','usage','status_details')})
        return data
original=ab.completion
def planned(system,text,limit):
    p=path_for('plus',lookup[text])
    save(p,text,'plan.in',dict(model='qwen-plus',system=system,task=text))
    data=original(system,text,limit)
    save(p,text,'plan.out',data)
    return data
single=ab.single
def logged(b,idx,mode):
    task=ab.tasks[idx];local.path=path_for(mode,task['task_id']);local.task=task['confirmed_task']
    if (local.path.parent.parent/(task['task_id']+'.json')).exists():return
    save(local.path,local.task,'start',dict(arm=mode,pos=idx+1,version=ab.version))
    single(b,idx,mode)
    save(local.path,local.task,'end',{})
ab.Executor=Trace;ab.single=logged;ab.completion=planned
def run():
    n=int(sys.argv[2])
    jobs=[(idx,m) for j,idx in enumerate(order[5:]) for m in (('solo','plus') if j%2==0 else ('plus','solo'))]
    print('version',ab.version,'jobs',len(jobs),flush=True)
    with ThreadPoolExecutor(max_workers=n) as planner,ThreadPoolExecutor(max_workers=n) as pool:
        ab.planner=planner
        active=[pool.submit(ab.worker,jobs[i::n]) for i in range(n)]
        while not all(f.done() for f in active):
            try:build()
            except OSError:pass
            time.sleep(20)
        build()
        for f in active:f.result()
if __name__=='__main__':run()
