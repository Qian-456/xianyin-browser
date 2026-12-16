"""Summarize local Chrome voice timings without printing speech or page data."""
import json
import sys
from report_voice_timing import read, quantiles, tokens


def summarize(files):
    trials = []
    for rows in files:
        for row in rows:
            if 'status' in row:
                trials.append(row.copy())
            elif trials and row['trial']==trials[-1]['trial']:
                trials[-1]['correct']=row.get('correct')
    full = [r for r in trials if r['chain']]
    timing = {key:quantiles([r[key] for r in full if r.get(key) is not None])
              for key in ('created','delta','done','response_done','first_audio','ready','playback','end')}
    for key in ('launch','landed','end'):
        timing['search_'+key] = quantiles([s[key] for r in full for s in r['steps']
                                           if s['tool']=='search' and key in s])
    return dict(attempts=len(trials),submitted=sum(r['end'] is not None for r in trials),
                complete=len(full),rated=sum(r.get('correct') is not None for r in full),
                correct=sum(r.get('correct') is True for r in full),
                complete_ms_p50_p90_p95=timing,usage=tokens(trials))


if __name__=='__main__':
    print(json.dumps(summarize(map(read,sys.argv[1:])),indent=2))
