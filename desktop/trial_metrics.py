"""Pair by app/action/feature, not counts. Missing data is never a successful replay."""
from collections import Counter
import json
from pathlib import Path
from statistics import median

PASSED = frozenset({'window_ok','listed','found','verified'})


def load(folder):
    items = [json.loads(line) for line in (Path(folder)/'operations.jsonl').read_text('utf8').splitlines()]
    if len({x['version'] for x in items})!=1 or len({x['id'] for x in items})!=len(items):
        raise ValueError('mixed versions or duplicate observations')
    if any(x['group']!='train' or x['elapsed_ms']<0 for x in items):
        raise ValueError('wrong split or invalid elapsed time')
    return items


def identity(row):
    return row['app'],row['action'],row['feature']


def pair(data,first,repeat):
    def keyed(phase):
        result = {}
        for item in data:
            if 'phase' not in item and item['action']=='启动中心':
                continue
            if item['phase']!=phase:
                continue
            k = identity(item)
            if k in result:
                raise ValueError('duplicate per-phase action')
            result[k] = item
        return result
    a,b = keyed(first),keyed(repeat)
    if a.keys()!=b.keys():
        raise ValueError('incomplete pair')
    return {k:(a[k],b[k]) for k in a}


def stats(pairs):
    ok = {k for k,(a,b) in pairs.items() if a['result'] in PASSED and b['result'] in PASSED}
    times = [round(median(pairs[k][i]['elapsed_ms'] for k in ok),2) if ok else None for i in (0,1)]
    return ok,times


def compare(baseline,basic,interfaces,apps):
    groups = {}
    summary = {}
    for first,repeat in [('fixed','repeat'),('extra','extra_repeat'),('window_first','window_repeat')]:
        pairs = pair(basic,first,repeat)
        passed,times = stats(pairs)
        reference = {identity(x) for x in baseline if x['phase']==first and x['result'] in PASSED}
        if first=='fixed' and Counter(k[0] for k in pairs)!=Counter({app:5 for app in apps}):
            raise ValueError('expected five per app')
        groups[first] = pairs
        summary[first] = dict(total=len(pairs),verified=len(passed),lost=sorted(reference-passed),
                              new=sorted(passed-reference),median_ms=times)
    commands = pair(interfaces,'first','repeat')
    if {k[0] for k in commands if commands[k][0]['backend']=='catalog'}!=set(apps):
        raise ValueError('missing application')
    for name in ('catalog','metadata','direct'):
        pairs = {k:pairing for k,pairing in commands.items()
                 if (pairing[0]['backend'] if pairing[0]['backend'] in ('catalog','metadata') else 'direct')==name}
        groups[name] = pairs
        passed,times = stats(pairs)
        summary[name] = dict(total=len(pairs),verified=len(passed),median_ms=times)
    return groups,summary
