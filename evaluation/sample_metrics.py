"""Paired local metrics. Missing runs must remain visible. No answers in output."""
import json,sys,statistics
from pathlib import Path
from review_bc import metrics


def measure(root,tag,tasks,indices):
    totals=[0]*5
    tokens=[]
    matched=0
    seconds=0
    nkeys=0
    started=[]
    ended=[]
    for i in indices:
        t=tasks[i-1]
        p=root/f'private-xy-{tag}-B'/(t['task_id']+'.json')
        d=json.loads(p.read_text(encoding='utf8'))
        if d['id']!=t['task_id'] or d['pos']!=i or d['arm']!='B':raise ValueError('unpaired')
        if not (d.get('stop') or d.get('error')):raise ValueError(f'{i} still running')
        m=metrics(d)
        totals=[x+y for x,y in zip(totals,m)]
        tokens.append(sum(m[:4]))
        seconds+=d['seconds']
        started.append(d['started'])
        ended.append(d['started']+d['seconds'])
        keyed=bool(t.get('answer'))
        nkeys+=keyed
        passed=keyed and d.get('exact_match') is True
        matched+=passed
        print(i,d.get('error') or d['stop'],passed if keyed else 'review',tokens[-1],d['seconds'],len(d['observations']))
    cost=sum(x*y for x,y in zip(totals,[1.5,4.5,.8,2,-.64]))/1e6
    return dict(tag=tag,keyed=nkeys,exact=matched,usage=totals,tokens=sum(tokens),median=statistics.median(tokens),
                p90=sorted(tokens)[(len(tokens)*9-1)//10],seconds=round(seconds,2),span=round(max(ended)-min(started),2),estimated=round(cost,5))


if __name__=='__main__':
    root=Path(sys.argv[1]).resolve()
    sys.path.append(str(root))
    from split_v1 import subset
    tasks=subset()
    indices=list(map(int,sys.argv[2].split(',')))
    if not 5<=len(set(indices))==len(indices)<=10 or not all(1<=i<=len(tasks) for i in indices):
        raise ValueError('use 5 to 10 distinct development tasks')
    for tag in sys.argv[3:]:
        if not tag.isalnum():raise ValueError('invalid tag')
        print(measure(root,tag,tasks,indices))
