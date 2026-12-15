"""Local paired evaluation of the last step using only previously read public text."""
from pathlib import Path
import sys,time,json
from compare_bc import Trace,norm
from requested_source import requested
from quantity_checks import early_interval
from fact_rows import passages,check,PROMPT


def run(root,old,tag,ids):
    if not old.isalnum() or not tag.isalnum() or not 5<=len(set(ids))==len(ids)<=10:raise ValueError('sample')
    sys.path.append(str(root))
    from split_v1 import subset
    tasks=subset()
    if not all(1<=n<=len(tasks) for n in ids):raise ValueError('development split')
    dest=root/f'private-xy-{tag}-B'
    dest.mkdir()
    for n in ids:
        task=tasks[n-1]
        file=task['task_id']+'.json'
        src=json.loads((root/f'private-xy-{old}-B'/file).read_text('utf8'))
        if src['pos']!=n or src['id']!=task['task_id'] or src.get('error') or src.get('stop')!='finish':raise ValueError('incomplete')
        goal=task['confirmed_task']
        pages={o['id']:(o['url'],o['text']) for o in src['observations'] if o['action']=='read' and
               o.get('text') and o['result'].get('status')=='loaded' and o['url'].startswith('https://')}
        spec=requested(goal)
        required=[s for s,(url,_) in pages.items() if spec and spec.matches(url)]
        data=dict(id=task['task_id'],pos=n,arm='B',events=[],calls=[],observations=[],started=time.time(),
                  mode='fact_replay',parent=old,matched_sources=required)
        trace=Trace(dest/file,goal,data)
        try:
            result=early_interval(goal,spec,pages)
            if result:data['early_finish']=result['method']
            elif not pages or (spec and not required):
                result=dict(answer='',status='insufficient',missing=['required evidence unavailable'])
            else:
                rows=passages(goal,pages)
                sources={s:u for s,(u,_) in pages.items() if any(k.startswith(s+'.') for k in rows)}
                state=dict(task=goal,required_source_ids=required,sources=sources,rows=rows)
                raw=trace.ask(PROMPT,state)
                result=check(raw,rows,required)
                data['replaced_usage']=src['events'][-1]['usage']
                data['replaced_seconds']=src['events'][-1]['seconds']
            data['result']=result
            if task.get('answer'):
                data['exact_match']=bool(result['answer']) and norm(result['answer'])==norm(task['answer'])
            data['stop']='replay'
            print(n,result['status'],data.get('exact_match'),flush=True)
        except Exception as exc:
            data['error']=type(exc).__name__
            raise
        finally:
            trace.save()
            trace.client.close()


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve(),sys.argv[2],sys.argv[3],list(map(int,sys.argv[4:])))
