"""Recompute metrics locally from a fixed B run. Never posts traces to a judge."""
import csv, json, math, sys, statistics
from collections import Counter
from pathlib import Path
from html import escape
from review_bc import metrics

def percentile(xs,p):
    return sorted(xs)[math.ceil(len(xs)*p)-1] if xs else 0

def summary(rows):
    called=[x for x in rows if x['tokens']]
    ok=sum(x['verdict']=='通过' for x in rows)
    amounts=[x['tokens'] for x in called]
    return dict(count=len(rows),calls=len(called),passed=ok,review=sum(x['verdict']=='待核' for x in rows),
        unsupported=sum(x['verdict']=='不支持' for x in rows),errors=sum(x['verdict']=='异常' for x in rows),
        tokens=sum(amounts),median=statistics.median(amounts) if amounts else 0,p90=percentile(amounts,.9),
        amortized=round(sum(amounts)/ok) if ok else '—',seconds=round(sum(x['seconds'] for x in rows),1),
        estimated=round(sum(x['estimated'] for x in rows),5))

def evaluate(t,d,review):
    obs=d['observations']
    result=d.get('result') or {}
    stop=d.get('stop') or d.get('error') or 'incomplete'
    answer=str(result.get('answer','')).strip()
    if stop=='unsupported':verdict='不支持'
    elif d.get('error') or stop in ['startup_error','incomplete']:verdict='异常'
    elif not answer:verdict='未通过'
    elif d.get('exact_match') is True or d.get('page_ok') is True:verdict='通过'
    elif d.get('exact_match') is False:verdict='未通过'
    else:verdict='待核'
    note=''
    if answer and review and verdict not in ('异常','不支持'):
        verdict,note=review
        assert verdict in ('通过','未通过','待核') and note
    rti,rto,pi,po,cache=metrics(d)
    cost=(1.5*rti+4.5*rto+.8*pi+2*po-.64*cache)/1e6
    states=Counter(o.get('result',{}).get('status') for o in obs)
    loaded=sum(o['action'] in ('read','catalog','nearby','drive') and o.get('result',{}).get('status') in ('loaded','indexed') for o in obs)
    repeated=sum(states[s] for s in ('duplicate','read_a_source_first','unknown_id','invalid'))
    blocked=sum(states[s] for s in ('denied','challenge','login','restricted'))
    flags=[]
    if blocked:flags.append('访问受阻')
    if repeated:flags.append('重复或无效操作')
    if states['empty']+states['failed']:flags.append('页面空白或加载失败')
    if result.get('unverified_urls'):flags.append('未核实链接')
    if result.get('pending') or result.get('missing'):flags.append('缺项')
    if not loaded and obs:flags.append('未取得详情')
    if result.get('rejected_draft'):flags.append('拦截草稿')
    if verdict=='异常':flags.append('运行异常')
    if verdict=='不支持':flags.append('入口不支持')
    return dict(pos=d['pos'],category=t['category'],verdict=verdict,stop=stop,flags='、'.join(flags),
        seconds=d['seconds'],tokens=rti+rto+pi+po,rt_input=rti,rt_output=rto,plus_input=pi,
        plus_output=po,cached=cache,estimated=round(cost,8),plus_calls=len(d['events']),operations=len(obs),
        loaded=loaded,repeated=repeated,blocked=blocked,exact_match=d.get('exact_match',''),
        output_chars=len(answer),status=result.get('status',''),note=note)

def table(headers,items):
    def row(seq,col):
        return '<tr>'+''.join(f'<{col}>{escape(str(v))}</{col}>' for v in seq)+'</tr>'
    return '<div class="scroll"><table><thead>'+row(headers,'th')+'</thead><tbody>'+''.join(row(v,'td') for v in items)+'</tbody></table></div>'

def report(root,tag,folder):
    sys.path.insert(0,str(root))
    from split_v1 import subset
    tasks=subset()
    progress=[json.loads(s) for s in (folder/'progress.jsonl').read_text('utf8').splitlines() if s.strip()]
    done={r['n'] for r in progress}
    assert len(done)==len(progress) and all(1<=n<=75 for n in done)
    review=folder/'audit.json'
    notes=json.loads(review.read_text('utf8')) if review.exists() else {}
    rows=[]
    for n in sorted(done):
        t=tasks[n-1]
        p=root/f'private-xy-{tag}-B'/(t['task_id']+'.json')
        d=json.loads(p.read_text('utf8'))
        assert d['id']==t['task_id'] and d['pos']==n and d['arm']=='B'
        rows.append(evaluate(t,d,notes.get(str(n))))
    if not rows:return
    with (folder/'results.csv').open('w',newline='',encoding='utf-8-sig') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader();out.writerows(rows)
    groups={t['category']:[] for t in tasks}
    for r in rows:groups[r['category']].append(r)
    sums={k:summary(g) for k,g in groups.items()}
    total=summary(rows)
    sums['合计']=total
    print(json.dumps(sums,ensure_ascii=False))
    elapsed=max(r['at'] for r in progress)-min(r['at']-r['wall'] for r in progress)
    signals=Counter(f for r in rows if r['verdict']!='通过' for f in r['flags'].split('、') if f)
    print(signals)
    totals=[sum(r[k] for r in rows) for k in ['rt_input','rt_output','plus_input','plus_output','cached']]
    print(totals,round(elapsed,1))
    page="""<!DOCTYPE html><html lang=zh-CN><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>弦音 B · 训练集基线</title>
    <style>body{font:15px/1.65 system-ui;color:#17344a;background:#f4f7fa;margin:3% 5%}h1{font-size:30px}h2{margin:32px 0 8px}b{color:#00705f}article{display:flex;gap:12px;flex-wrap:wrap}section{flex:1;min-width:145px;background:white;padding:16px;border-radius:12px}strong{display:block;font-size:26px}.scroll{overflow:auto;background:white;border-radius:12px}table{border-collapse:collapse;white-space:nowrap;width:100%;font-variant-numeric:tabular-nums}td,th{padding:10px 12px;text-align:right;border-bottom:1px solid #e7edf0}td:first-child,th:first-child{text-align:left}th{background:#13364a;color:white;position:sticky;top:0}tr:hover{background:#e4f5ed}input,select{padding:8px;margin:6px 10px 14px 0;border:1px solid #abc;border-radius:6px}#details .scroll{max-height:68vh}small{color:#476278}</style>"""
    page+=f"<small>BU Bench V1　/　固定训练集　/　{escape(tag)}　/　仅本机</small><h1>弦音 B · {len(rows)} / 75 已记录</h1><article>"
    for label,value in [('已核验通过',f"{total['passed']} / 75"),('模型用量',f"{total['tokens']:,}"),('费用估算',f"¥{total['estimated']:.4f}"),('并行墙钟时间',f'{elapsed/60:.1f} 分钟')]:
        page+=f'<section>{label}<strong>{value}</strong></section>'
    keyed=[r for r in rows if tasks[r['pos']-1].get('answer')]
    hits=sum(r['exact_match'] is True for r in keyed)
    page+=f'</article><h2>参考答案精确匹配 {hits} / {len(keyed)}</h2><p>空答案计失败。下表是冻结基线的本地复核，允许人工核实语义。模型自报完成不计通过。</p>'
    verified=set()
    for extra in sys.argv[4:]:
        batch=[]
        for path in (root/f'private-xy-{extra}-B').glob('*.json'):
            d=json.loads(path.read_text('utf8'))
            assert 1<=d['pos']<=len(tasks)
            task=tasks[d['pos']-1]
            assert task['category']=='InteractionTests' and d['id']==task['task_id'] and d['arm']=='B'
            batch.append(d)
            if d.get('page_ok') is True and d.get('stop')=='verified':verified.add(d['pos'])
        page+=f"<p>交互补测 {escape(extra)} 共 {len(batch)} 题，累计页面验证通过 {len(verified)} / 15。分轮去重，不计入基线。</p>"
    page+='<h2>基线分类表现</h2>'
    page+=table(['类别','已记录','通过','待核','不支持','异常','Token 合计','中位数','P90','每通过一题','累计秒','估算元'],
        [[k]+[v[a] for a in ('count','passed','review','unsupported','errors','tokens','median','p90','amortized','seconds','estimated')] for k,v in sums.items()])
    page+=f"<p>Realtime 输入 {totals[0]:,}、输出 {totals[1]:,}。Plus 输入 {totals[2]:,}、输出 {totals[3]:,}。其中缓存输入 {totals[4]:,}，已含在输入内。</p>"
    page+='<p>每类固定 15 题。不支持、运行异常和未核验不计通过。短答案先精确匹配，再复核格式和语义；开放题按必填项与证据人工核验。非官方评分。中位数和 P90 只含返回用量的题。每通过一题按该组全部已记录 Token 摊销，包含未通过题。费用按原实验单价估计，未返回用量不计。</p>'
    page+='<h2>未通过或待核题的回放信号</h2><p>同一题可能出现多个信号。页面受阻等事件不一定是最终失败原因。</p>'+table(['信号','涉及题数'],signals.most_common())
    page+='<h2>逐题回放索引</h2><select id="cat"><option value="">所有类别</option>'+''.join(f'<option>{k}</option>' for k in groups)+'</select><input id="q" placeholder="按状态、原因或题号筛选"><div id="details">'
    page+=table(['序号','类别','判定','秒','Token','Plus 次数','动作数','重复或无效','终止状态','复核说明','信号'],
        [[r[k] for k in ('pos','category','verdict','seconds','tokens','plus_calls','operations','repeated','stop','note','flags')] for r in rows])
    page+='''</div><script>function filterRows(){document.querySelectorAll('#details tbody tr').forEach(r=>r.hidden=!!((cat.value&&r.cells[1].textContent!==cat.value)||!r.textContent.toLowerCase().includes(q.value.toLowerCase())))}document.getElementById('cat').onchange=filterRows;document.getElementById('q').oninput=filterRows;</script></html>'''
    (folder/'report.html').write_text(page,encoding='utf8')
if __name__=='__main__':
    report(Path(sys.argv[1]).resolve(),sys.argv[2],Path(sys.argv[3]).resolve())
