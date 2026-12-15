"""Read paired local trials without re-running apps or printing private UI data."""
import argparse
import json
from pathlib import Path
from desktop.trial_metrics import compare,identity,load,pair,stats,PASSED


def check_catalog(directory,data,apps):
    for app in apps:
        record = json.loads((directory/(app+'.json')).read_text('utf8'))
        rows = [x for x in data if x['app']==app]
        if [x['id'] for x in rows]!=[x['id'] for x in record['operations']]:
            raise ValueError('ledger mismatch')
        expected = {x['name'] for x in record['actions']}
        executed = {x['feature'] for x in rows if x['backend']!='catalog'}
        if expected!=executed:
            raise ValueError('not every candidate was exercised')


def main():
    parser = argparse.ArgumentParser()
    for option in ('baseline','basic','interfaces'):
        parser.add_argument('--'+option,type=Path,required=True)
    parser.add_argument('--state',type=Path,action='append',default=[])
    opts = parser.parse_args()
    apps = json.loads(Path(__file__).with_name('basic_split.json').read_text('utf-8-sig'))['train']
    base,ui,api = [load(directory) for directory in (opts.baseline,opts.basic,opts.interfaces)]
    check_catalog(opts.interfaces,api,apps)
    groups,summary = compare(base,ui,api,apps)
    initial = {identity(r) for r in base if r['phase'] in ('fixed','extra') and r['result'] in PASSED}
    reproduced = stats(groups['fixed'])[0] | stats(groups['extra'])[0]
    totals = ui+api
    for i,folder in enumerate(opts.state):
        records = load(folder)
        if records[0]['version']!=ui[0]['version']:
            raise ValueError('state check used a different build')
        checks = pair(records,'extra','extra_repeat')
        verified,times = stats(checks)
        summary['state_'+str(i)] = dict(total=len(checks),verified=len(verified),median_ms=times)
        reproduced.update(verified)
        totals.extend(records)
    summary['known_across_states'] = dict(total=len(initial),reproduced=len(initial & reproduced),
                                          missing=sorted(initial-reproduced))
    summary['totals'] = dict(observations=len(totals),elapsed_ms=round(sum(x['elapsed_ms'] for x in totals),2),
                             model_api_usd=sum(x['model_api_usd'] for x in totals),
                             tool_calls=sum(x['tool_calls'] for x in totals))
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
