"""Aggregate local timing files. Never print audio, generated content, or event IDs."""
import json
import math
import sys
from collections import Counter
from pathlib import Path


def read(path):
    raw = Path(path).read_bytes()
    enc = 'utf-16' if raw.startswith(b'\xff\xfe') else 'utf-8-sig'
    return [json.loads(s) for s in raw.decode(enc).splitlines() if s.strip()]


def quantiles(values):
    x = sorted(values)
    return [round(x[math.ceil(p*len(x))-1],2) for p in (.5,.9,.95)] if x else []


def tokens(rows):
    usage = []
    for row in rows:
        val = row.get('usage')
        usage.extend(val if isinstance(val,list) else [val])
    stats = Counter()
    for u in usage:
        if not u:
            stats['unknown'] += 1
            continue
        stats['responses'] += 1
        for side in ('input','output'):
            details = u[side+'_tokens_details']
            for k in ('audio','text'):
                stats[side+'_'+k] += details.get(k+'_tokens',0)
            assert sum(details.get(k+'_tokens',0) for k in ('audio','text'))==u[side+'_tokens']
    stats['yuan'] = round((1.5*stats['input_text']+6*stats['input_audio']+
                           4.5*stats['output_text']+12*stats['output_audio'])/1e6,6)
    return dict(stats)


def summary(rows):
    stages = {}
    stop = 'release' if rows[0]['vad']==0 else 'input_audio_buffer.speech_stopped'
    created = 'response.created'
    done = 'response.function_call_arguments.done'
    for label,a,b in [
        ('detection','end',stop),('model',stop,created),('arguments',created,done),
        ('dispatch',done,'dispatch'),('executor','dispatch','action'),
        ('first','end','action'),('setUrl','action','returned'),
        ('load','action','loaded'),('next','followup','second_response.created'),
        ('draft_args','second_response.created','second_'+done),
        ('draft_write','second_'+done,'draft'),('total','end','draft')]:
        values = [r[b]-r[a] for r in rows if a in r and b in r and not r.get('split')]
        if values:
            stages[label] = quantiles(values)
    return dict(n=len(rows),status=dict(Counter(r['status'] for r in rows)),
                pages=dict(Counter(r.get('page','unobserved') for r in rows)),
                actions=sum(r['writes'] for r in rows),usage=tokens(rows),ms=stages)



def paired(rows):
    a = [r for r in rows if r['case']=='520']
    b = [r for r in rows if r['case']=='0']
    pairs = [(x,y) for x,y in zip(a,b) if x['status']==y['status']=='ok']
    for metric in ('action','draft'):
        def duration(r):
            return r[metric]-r['end']
        gains = [100*(1-duration(y)/duration(x)) for x,y in pairs]
        print(metric,'matched',len(pairs),'at least 20%',sum(g>=20 for g in gains),
              'paired gain %',quantiles(gains))
        if pairs:
            base = quantiles([duration(x) for x,y in pairs])[0]
            rest = quantiles([y[metric]-y['release'] for x,y in pairs])[0]
            print('approximate release budget ms',round(base*.8-rest,2))


if __name__=='__main__':
    for path in sys.argv[1:]:
        rows = read(path)
        print(path,len(rows),rows[0]['start'],rows[-1]['stop'])
        for key in dict.fromkeys(r['case'] for r in rows):
            print(key,json.dumps(summary([r for r in rows if r['case']==key])))
        paired(rows)
