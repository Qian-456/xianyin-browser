"""Offline BU B reporting. DashScope search incurs model tokens AND tool calls."""
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
from statistics import median
import sys
from review_bc import metrics


def summary(root, tag, tasks, positions):
    if not tag.isalnum():
        raise ValueError('invalid tag')
    runs = []
    for pos in positions:
        task = tasks[pos - 1]
        path = root / f'private-xy-{tag}-B' / (task['task_id'] + '.json')
        d = json.loads(path.read_text(encoding='utf8'))
        if (d['id'], d['pos'], d['arm']) != (task['task_id'], pos, 'B') or not task.get('answer'):
            raise ValueError('expected paired keyed B run')
        if not (d.get('stop') or d.get('error')):
            raise ValueError('unfinished')
        runs.append(d)
    usage = [0] * 5
    tokens, searches, calls, unknown = [], [], 0, 0
    for d in runs:
        row = metrics(d)
        unknown += sum(not e.get('usage') for e in d['events'] + d['calls'])
        for s in d.get('web_search', []):
            searches.append(s)
            u = s.get('usage', {})
            count = u.get('plugins', {}).get('search', {}).get('count')
            unknown += int(count is None or 'input_tokens' not in u or 'output_tokens' not in u)
            calls += count or 0
            row[2] += u.get('input_tokens', 0)
            row[3] += u.get('output_tokens', 0)
            row[4] += (u.get('prompt_tokens_details') or {}).get('cached_tokens', 0)
        tokens.append(sum(row[:4]))
        usage = [a+b for a,b in zip(usage, row)]
    model = sum(n*p for n,p in zip(usage, (1.5, 4.5, .8, 2, -.64))) / 1e6
    times = [d['seconds'] for d in runs]
    first = min(d['started'] for d in runs)
    last = max(d['started'] + d['seconds'] for d in runs)
    def clock(t):
        return datetime.fromtimestamp(t, timezone(timedelta(hours=8))).isoformat(timespec='seconds')
    return dict(tag=tag, count=len(runs), exact=sum(d.get('exact_match') is True for d in runs),
                answered=sum(bool(d.get('result', {}).get('answer')) for d in runs),
                read=sum(any(o['action']=='read' and o.get('text') for o in d['observations']) for d in runs),
                errors=sum(bool(d.get('error')) for d in runs),
                first=clock(first), last=clock(last), span=round(last-first, 2),
                seconds=round(sum(times), 2), median_s=round(median(times), 2),
                usage=usage, tokens=sum(tokens), median_tokens=median(tokens),
                p90_tokens=sorted(tokens)[(len(tokens)*9-1)//10],
                rt=sum(len(d['calls']) for d in runs), planner=sum(len(d['events']) for d in runs),
                searches=len(searches), with_hits=sum(bool(s.get('hits')) for s in searches),
                search_calls=calls, missing_usage=unknown, model_yuan=round(model, 6),
                list_yuan=round(model + .003*calls, 6))


if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve()
    sys.path.append(str(root))
    from split_v1 import subset
    tasks = subset()
    positions = list(map(int, sys.argv[2].split(',')))
    if not 5 <= len(set(positions)) == len(positions) <= 10 or not all(1 <= i <= len(tasks) for i in positions):
        raise ValueError('expected 5-10 distinct development indices')
    for tag in sys.argv[3:]:
        print(json.dumps(summary(root, tag, tasks, positions)))
