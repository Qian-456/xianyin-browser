"""Local timing and search audit. Never exports queries or task contents."""
import json,sys,csv,re,statistics
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

def events(folder,uid):
    path=folder/'events'/(uid+'.jsonl')
    if not path.exists():return []
    out=[]
    for line in path.open(encoding='utf8',errors='replace'):
        try:out.append(json.loads(line))
        except ValueError:continue
    return out

def audit(x,ev):
    calls=x['calls']; pages=x['pages']
    observed=sum(c['ms'] for c in calls)/1000
    searches=Counter();urls=set();reads=0;no_new=0;loops=0;longest=0
    for j,m in enumerate(x['actions']):
        if 'link' in m:
            reads+=1;loops=0
        if not m.get('search'):continue
        searches[' '.join(m['search'].lower().split())]+=1
        if j+1>=len(pages):continue
        page=pages[j+1]
        if 'bing.com/search' not in page['url']:continue
        links=set(re.findall(r'https://[^\s<>]+',page['text'].partition('Links:\n')[2]))
        if not links-urls:no_new+=1
        urls.update(links)
        loops+=1;longest=max(longest,loops)
    ts=[e['ts'] for e in ev if e['event']=='response.create']
    done=[e['ts'] for e in ev if e['event']=='response.done']
    tail=round(ev[-1]['ts']-ts[-1],3) if ts and x.get('error')=='TimeoutError' and ev[-1]['event']=='end' else ''
    begin=ev[0]['ts'] if ev else None
    total=x['seconds']
    usage=[c.get('usage') or {} for c in calls]
    return [x['arm'],x['pos'],x.get('error',x['stop']),total,round(max(0,total-110),3),tail,round(observed,3),
            len(calls),sum(u.get('input_tokens',0) for u in usage),sum(u.get('input_tokens',0) for u in usage[8:]),
            sum(searches.values()),sum(searches.values())-len(searches),no_new,reads,longest,
            int(bool(calls and calls[-1].get('error')=='unexpected_final_call')),int(bool(x.get('reply','').strip())),
            round(ev[-1]['ts']-begin,3) if ev and ev[-1]['event']=='end' else '']
def run(base):
    data=[]
    for p in base.glob('private-ab-*/*.json'):
        x=json.loads(p.read_text())
        data.append(audit(x,events(p.parent,x['id'])))
    with (base/'逐题超时与循环.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow('组别 题号 退出原因 执行秒 超出110秒 最后请求至清理秒 模型响应累计秒 响应次数 输入token 第9轮起输入token 搜索提议 重复查询提议 未增加可见候选链接 详情提议 最长连续搜索 末轮工具拒绝 有最终文本 含上下文建销秒'.split())
        writer.writerows(sorted(data))
    for group in ('solo','plus','all'):
        a=[r for r in data if (group=='all' or r[0]==group) and r[2] not in ('KeyError','TimeoutError')]
        b=[r for r in a if r[2]=='budget']
        print(group,len(a),len(b), 'time min/median/max',min(r[3] for r in b),statistics.median(r[3] for r in b),max(r[3] for r in b))
        print('budget med generation',statistics.median(r[6] for r in b),'sums', [sum(r[i] for r in b) for i in (8,9,10,11,12,13,15,16)],'streak>=4',sum(r[14]>=4 for r in b))
        print('all totals',[sum(r[i] for r in a) for i in (8,9,10,11,12,13,15,16)])
    print('longest',sorted(data,key=lambda z:z[3],reverse=True)[:2])
    print('timeout',[(r[0],r[1],r[3],r[5]) for r in data if r[2]=='TimeoutError'])
if __name__=='__main__':run(Path(sys.argv[1]))
