"""Paired V1 train only. No benchmark data in the repo."""
import sys,os,json,time,urllib.request,hashlib,threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from replay_plan import solve_new,instruction,CheckedReplay,sync_playwright,order,now,guard
from todo_lane import TodoLane,Ticket
from channel import service_blocked, ProviderError

LABELS={'search','verify_source','check_date','check_units','multi_source','extract','count','sort','filter','calculate','compare','cite','exact_answer','required_fields','validate','confirm_success','check_scope','read_detail','check_all'}
PLAN='Select an ordered verification checklist for this browser task. JSON {"todo":["..."]} only. Use only these labels, no new ones: '+', '.join(sorted(LABELS))+'. Choose only relevant items. Do not answer the task.'
PROMPT=instruction.replace('Up to 8 actions.', 'Finish when verified. Avoid loops. Respect the time limit.')
class Safe(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def completion(system,text,limit):
    start=time.monotonic()
    req=urllib.request.Request('https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions',headers={
        'Authorization':'Bearer '+os.environ['DASHSCOPE_API_KEY'],'Content-Type':'application/json'},
        data=json.dumps(dict(model='qwen-plus',temperature=0,enable_thinking=False,max_tokens=limit,
        response_format={'type':'json_object'},messages=[dict(role='system',content=system),dict(role='user',content=text)])).encode())
    result={}
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({}),Safe).open(req,timeout=12) as response:
            data=json.load(response)
        result['usage']=data['usage']
        result['value']=json.loads(data['choices'][0]['message']['content'])
    except Exception as e:result['error']=type(e).__name__
    result['ms']=round((time.monotonic()-start)*1000)
    return result

class Executor(CheckedReplay):
    def turn(self,text,stats,final):
        if self.job and not self.sent and self.job.done() and not final:
            obj=self.job.result().get('value',{})
            self.sent=True
            if isinstance(obj,dict) and self.lane.merge(self.token,obj.get('todo'),LABELS) and self.lane.pending:
                text+='\nAdvisory checks only, original task and safety rules take priority: '+', '.join(self.lane.pending)
                self.trace['used_at']=len(stats)+1
        return super().turn(text,stats,final)

def single(b,idx,mode):
    task=tasks[idx]
    dest=base/('private-ab-'+mode)/(task['task_id']+'.json')
    if dest.exists():return
    r=dict(id=task['task_id'],pos=idx+1,version=version,category=task['category'],arm=mode,
           started=now(),pages=[],actions=[],loads=[],calls=[],decisions=[])
    ctx=b.new_context(accept_downloads=False,service_workers='block')
    ctx.route('**/*',guard)
    page=ctx.new_page();page.set_default_timeout(1500)
    start=time.monotonic();c=job=None
    try:
        c=Executor('qwen');c.setup(PROMPT)
        r.update(model=c.model,setup=round(time.monotonic()-start,3))
        job=planner.submit(completion,PLAN,task['confirmed_task'],128) if mode=='plus' else None
        c.trace=r;c.job=job;c.sent=False;c.lane=TodoLane()
        c.lane.reset(Ticket(task['task_id'],1,id(page)));c.token=c.lane.request()
        solve_new(task,c,page,r)
    except Exception as e:
        r['error']=type(e).__name__;r['stop']='exception'
        if isinstance(e,ProviderError):r['provider_code']=str(e)
    finally:
        r['seconds']=round(time.monotonic()-start,3);r['ended']=now()
        if c:c.close()
        ctx.close()
    if job:
        details=job.result().copy();details.pop('value',None);r['planner']=details
    tmp=dest.with_suffix('.part')
    tmp.write_text(json.dumps(r),encoding='utf8');tmp.replace(dest)
    print(mode,idx+1,r['stop'],r.get('match','review'),r.get('used_at','-'),r['seconds'],flush=True)

def worker(jobs):
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='msedge',headless=True)
        try:
            for idx,mode in jobs:
                if service_blocked.is_set():break
                single(b,idx,mode)
        finally:b.close()

if __name__=='__main__':
    base=Path(sys.argv[1]).resolve()
    sys.path.append(str(base))
    from split_v1 import subset
    tasks=subset()
    assert len(tasks)==len({t['task_id'] for t in tasks})==75
    here=Path(__file__).resolve().parent
    files=[here/name for name in ('compare_todo.py','replay_plan.py','pilot.py','checked_turn.py','channel.py','form_retry.py')]+[here.parent/name for name in ('public_queries.py','replanner.py','page_evidence.py','todo_lane.py')]
    version=hashlib.sha256(b''.join(p.read_bytes() for p in files)).hexdigest()[:16]
    for mode in ('solo','plus'):
        folder=base/('private-ab-'+mode);folder.mkdir(exist_ok=True)
        for f in folder.glob('*.json'):
            assert json.loads(f.read_text())['version']==version, 'frozen version changed'
    selection={'pilot':order[:5],'rest':order[5:]}[sys.argv[2]]
    jobs=[(idx,m) for j,idx in enumerate(selection) for m in (('solo','plus') if j%2==0 else ('plus','solo'))]
    n=int(sys.argv[3])
    print('version',version,'jobs',len(jobs),flush=True)
    with ThreadPoolExecutor(max_workers=n) as planner, ThreadPoolExecutor(max_workers=n) as pool:
        list(pool.map(worker,[jobs[i::n] for i in range(n)]))
