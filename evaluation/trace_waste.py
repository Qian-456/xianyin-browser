"""Offline attribution of model usage to observed outcomes. No simulated accuracy."""
from collections import Counter
import json,sys
from pathlib import Path
from capabilities import normalize
from compact_loop import clean

def classify(d):
    """Pair a planner request with a subsequent action only on an aligned trace."""
    counters=Counter()
    if d['stop']=='unsupported':return counters
    obs=d['observations']
    # Catalogue proof reads have no explicit event boundary. Exclude them from pairing.
    pos=len(obs) if any(o['action']=='catalog' for o in obs) else 1
    for e in d['events']:
        amount=sum((e.get('usage') or {}).get(k,0) for k in ('prompt_tokens','completion_tokens'))
        counters['plus']+=amount
        try:
            state=json.loads(e['input']['messages'][-1]['content'])
            if 'sources' in state:
                counters['final']+=amount
                continue
            delta=json.loads(e['output'][0]['message']['content'])
            if not isinstance(delta,dict):raise ValueError()
        except (KeyError,IndexError,TypeError,ValueError):
            counters['unparsed']+=amount
            continue
        counters['plans']+=1
        if not delta.get('ops') or delta.get('defer') or not isinstance(delta['ops'][0],dict):
            counters['no_op_proposed']+=amount
            continue
        try:
            # Local logs redact the task. Re-enable geographical aliases only when advertised.
            kind,v=normalize(delta['ops'][0],'maps' if 'drive' in state.get('available',{}) else '')
        except (KeyError,ValueError,TypeError):
            counters['invalid_proposal']+=amount
            continue
        if pos>=len(obs) or (obs[pos]['action'],clean(obs[pos]['value']))!=(kind,v):
            counters['unpaired']+=amount
            continue
        current=obs[pos]
        pos+=1
        if pos<len(obs) and obs[pos]['action']=='drive' and kind=='read':pos+=1
        status=current['result'].get('status')
        counters['paired']+=1
        if status in ('duplicate','read_a_source_first','invalid','unknown_id'):
            counters['waste']+=amount
            counters['waste_calls']+=1
            counters[status+'_tokens']+=amount
        if status in ('empty','failed','restricted','denied','login','challenge'):
            counters['unavailable']+=amount
        if (kind=='find' and not current['result'].get('matches') or kind=='links' and not current['result'].get('links')) and not status:
            counters['empty_local']+=amount
    return counters

def main(folder):
    counts=Counter();by_task=[]
    for path in Path(folder).glob('*.json'):
        d=json.loads(path.read_text('utf8'))
        if not d.get('stop'):continue
        row=classify(d)
        counts.update(row)
        by_task.append((row['waste'],d['pos']))
    print('attribution',dict(counts))
    print('top duplicate/invalid action tokens and task sequence',sorted(by_task,reverse=True)[:6])
if __name__=='__main__':main(sys.argv[1])
