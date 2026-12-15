"""Local aggregate dashboard, no webpage content or answer text exported."""
import csv,json,sys,statistics,time,os
from collections import Counter
from pathlib import Path
from html import escape
from datetime import datetime
base=Path(sys.argv[1]).resolve()
old={r['id']:r for r in csv.DictReader((base/'逐题配对.csv').open(encoding='utf-8-sig'))}
def load(folder):
    records=[json.loads(p.read_text()) for p in (base/folder).glob('*.json')]
    assert all(x['id'] in old for x in records)
    return {x['id']:x for x in records}
prev=load('private-replay')
index=sorted(prev,key=lambda k:prev[k]['pos'])
assert len(index)==75
pilot=index[::15]
def verdict(x):
    if not x:return '未跑'
    if x.get('error'):return '异常'
    if 'match' in x:return '通过' if x['match'] else '未过'
    if not x.get('reply','').strip() or x['reply'].strip().upper() in ('NEED_USER','UNKNOWN','N/A'):return '未过'
    return '待核'
def stats(x):
    if not x:return ['未跑']+['']*8
    usages=[c.get('usage') or {} for c in x['calls']]
    pl=x.get('planner',{}).get('usage',{})
    return [verdict(x),x['stop'],x['seconds'],len(x['calls']),sum(u.get('input_tokens',0) for u in usages),sum(u.get('output_tokens',0) for u in usages),pl.get('prompt_tokens',0),pl.get('completion_tokens',0),x.get('used_at','')]
def table(rows):
    return '<table>'+''.join('<tr>'+''.join('<td>'+escape(str(x))+'</td>' for x in row)+'</tr>' for row in rows)+'</table>'
def build():
    a,b=load('private-ab-solo'),load('private-ab-plus')
    n=len(a)+len(b)
    page="""<!DOCTYPE html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>弦音 · 千问双组对照</title>
    <style>body{font:16px/1.6 system-ui;margin:4% auto;padding:0 4%;max-width:1260px;background:#f4f7fb;color:#173049}section{overflow:auto;border-radius:12px;background:white;margin:14px 0}table{border-collapse:collapse;white-space:nowrap;width:100%}td{padding:10px;border-bottom:1px solid #e5ebf0}tr:first-child{background:#173049;color:white;position:sticky;top:0}tr:hover:not(:first-child){background:#e5f5f1}b{color:#08735f}small{color:#597185}</style>"""
    if n<150:page+='<meta http-equiv=refresh content=45>'
    page+=f'<small>BU V1　·　固定训练集　·　隔离 Edge　·　{datetime.now():%Y-%m-%d %H:%M:%S}</small><h1>千问 Realtime 与并行 Plus</h1><b>已记录 {n}/150 次　同题配对 {len(a.keys()&b.keys())}/75</b><p>首批每类一题。自动判定覆盖事实题、检索题与模拟表单。开放题有实质答复时待核，未核实不计入已通过。异常与未跑单列。旧版数据仅作背景参考。</p>'
    paired=[k for k in index if k in a and k in b and not a[k].get('error') and not b[k].get('error')]
    errors=sum(bool(x.get('error')) for x in [*a.values(),*b.values()])
    page+=f'<p><b>去除运行异常后，同题可比 {len(paired)} / 75。异常记录 {errors} 次。</b> 下表只在两侧都正常结束的题目上比较，正常结束包括达到时间预算、页面拒绝和等待人工处理。</p>'
    for label,keys in [('同题可比样本',paired),('首批 5 题',pilot),('全部 75 题',index)]:
        if not keys:continue
        rows=[['方案','记录','通过','未过','待核','异常','中位秒','实时输入','实时输出','规划输入','规划输出','清单采用']]
        for name,data in [('原千问',None),('上次复测',prev),('本轮单模型',a),('本轮并行 Plus',b)]:
            if data is None:
                wins=sum(int(old[k]['qwen']) for k in keys)
                rows.append([name,len(keys),wins,len(keys)-wins,0,0,round(statistics.median(float(old[k]['qwen_s']) for k in keys),2)]+['—']*5);continue
            part=[stats(data[k]) for k in keys if k in data]
            cnt=Counter(x[0] for x in part)
            if data is prev:cnt['未过']+=cnt.pop('待核',0)
            rows.append([name,len(part),cnt['通过'],cnt['未过'],cnt['待核'],cnt['异常'],round(statistics.median(x[2] for x in part),2) if part else '—']+[sum(x[i] for x in part) for i in range(4,8)]+[sum(bool(x[8]) for x in part)])
        page+='<h2>'+label+'</h2><section>'+table(rows)+'</section>'
    header=['序号','类别','旧千问','上次']+[group+col for group in ('单模型','并行') for col in ('结果','停止','秒','轮','输入','输出','规划输入','规划输出','清单采用轮')]
    full=[header]+[[prev[k]['pos'],old[k]['group'],old[k]['qwen'],int(prev[k].get('match',False))]+stats(a.get(k))+stats(b.get(k)) for k in index]
    short=[[x[i] for i in (0,1,2,3,4,5,6,13,14,15,21)] for x in full]
    page+='<h2>逐题对照</h2><p>1 为通过，0 为未过。budget 表示在下一次观察时触发时间预算，verified 表示页面出现成功信号。清单采用轮表示清单被加入模型上下文，不能证明模型遵循了所有建议。</p><section style="max-height:650px">'+table(short)+'</section><small>实时模型 qwen3.8-omni-flash-realtime，文字通道。Plus 仅生成一次清单。两组均用 110 秒软预算，无固定步数，首次加载与末轮响应可使总耗时超过预算。用量来自成功返回的回执，不等同账单。非官方评测。</small>'
    for ext in ('csv','html'):
        dest=base/('千问双组对照.'+ext)
        temp=dest.with_suffix('.'+ext+'.tmp')
        if ext=='csv':
            with temp.open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(full)
        else:temp.write_text(page,encoding='utf8')
        try:temp.replace(dest)
        except PermissionError:pass
    print(n,datetime.now().isoformat(timespec='seconds'),flush=True)
    return n
if __name__=='__main__':
    for _ in range(300):
        if build()==150 or '--watch' not in sys.argv:break
        time.sleep(25)
