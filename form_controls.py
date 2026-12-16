import json,re
from pathlib import Path
from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import Qt,QTimer
JS=r"""(cmd=>{
 const norm=s=>String(s||'').trim().replace(/\s+/g,' ').replace(/[:：*]$/,'').trim().toLowerCase()
 const fields=Array.from(document.querySelectorAll('select,input[type=date],input[type=number],input[type=search],input[type=text],input:not([type])')).filter(e=>!e.matches(":disabled")&&!e.readOnly&&!e.multiple&&(e.type!=="text"||/^(off|on)?$/i.test(e.autocomplete))&&e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})&&e.getClientRects().length)
 const label=e=>e.getAttribute('aria-label')||Array.from(e.labels||[]).map(x=>{let n=x.cloneNode(true);n.querySelectorAll('input,select').forEach(c=>c.remove());return n.textContent.trim()}).join(' ')||e.placeholder||e.name||(e.id?'#'+e.id:'')
 const options=e=>Array.from(e.options||[]).filter(o=>!o.disabled&&!o.closest('optgroup[disabled]'))
 if(!cmd.name)return {msg:fields.slice(0,18).map(e=>label(e)+(e.id&&label(e)!=='#'+e.id?' (#'+e.id+')':'')+'  ·  '+(e.options?options(e).slice(0,8).map(o=>o.text).join(' / '):e.type)).join('\n')||'本页没有可识别的标准筛选控件。'}
 const matches=fields.filter(e=>(norm(label(e))===norm(cmd.name)||(e.id&&cmd.name==='#'+e.id)))
 if(matches.length!==1)return {msg:matches.length?'找到同名控件，请手动选择。':'未找到匹配的字段。请先输入「列出筛选项」。'}
 const el=matches[0]
 let value=cmd.value
 if(el.options){
   const opts=options(el).filter(o=>norm(o.text)===norm(value))
   if(opts.length!==1)return {msg:'选项不存在或有重名。'}
   value=opts[0].value
 }else{
   const probe=el.cloneNode();probe.value=value
   if(!probe.value||!probe.validity.valid)return {msg:'请检查字段格式或取值范围。'}
 }
 if(cmd.verify)return {ok:el.value===value}
 if(!cmd.apply)return {ready:true,kind:el.type}
 if(el.type!==cmd.kind)return {msg:'页面控件已变化。'}
 el.value=value
 el.dispatchEvent(new Event('input',{bubbles:true}))
 el.dispatchEvent(new Event('change',{bubbles:true}))
 return {ok:el.isConnected&&el.value===value,msg:el.isConnected&&el.value===value?'已设置 '+cmd.name+' 为 '+cmd.value+'。请核对页面结果。':'控件发生变化，请核对当前页面。'}
})"""
def preview(w,expr,cb,valid):
    """Wait briefly for dynamic forms without ever replaying a write."""
    gen=w.gen
    def probe(left):
        if gen!=w.gen or not valid():return
        def done(result):
            if gen!=w.gen or not valid():return
            msg=(result or {}).get('msg','')
            if left and msg.startswith(('未找到匹配的字段','选项不存在')):
                QTimer.singleShot(200,lambda:probe(left-1))
            else:cb(result)
        w.js(expr,done)
    probe(3)

def verify_later(w,rows,reply,valid,gen):
    # Read from the live DOM again after change handlers and framework re-renders.
    clean=[dict(name=x['name'],value=x['value'],verify=True) for x in rows]
    expr='('+json.dumps(clean)+').map(x=>('+JS+')(x).ok===true)'
    def probe(last=False):
        if not valid() or w.gen!=gen:return
        def checked(flags):
            if not valid() or w.gen!=gen:return
            if not last:
                QTimer.singleShot(300,lambda:probe(True))
                return
            if not flags or len(flags)!=len(rows):return reply('复核失败，页面已变化。')
            bad=[x['name'] for x,ok in zip(rows,flags) if not ok]
            if bad:return reply('复核失败，字段被重置或消失：'+'、'.join(bad))
            reply('已核对 '+str(len(rows))+' 个字段。')
        w.js(expr,checked)
    QTimer.singleShot(150,probe)

def control(w,t,reply,valid=lambda:True):
    m=re.fullmatch(r'点选(候选|日期)\s+(.+)',t)
    if m:choose(w,m[1],date_value(m[2]) if m[1]=='日期' else m[2],reply,valid);return True
    rows=parse(t)
    if rows is not None:batch(w,rows,reply,valid);return True
    m=re.fullmatch(r'(?:选择|填写|设置筛选)\s+(.+?)\s*[=＝]\s*(.+)',t)
    if not m and t!='列出筛选项':return False
    cmd={'name':m[1].strip(),'value':date_value(m[2].strip())} if m else {}
    gen=w.gen
    def cb(r):
        if not r:return reply('无法读取控件。')
        if cmd.get('apply') and r.get('ok'):return verify_later(w,[cmd],reply,valid,gen)
        if cmd.get('apply'):return reply('复核失败，'+r.get('msg','请检查页面。'))
        if not r.get('ready'):return reply(r['msg'])
        d=QMessageBox(w);d.setTextFormat(Qt.PlainText)
        d.setWindowTitle('弦音 · 确认网页操作')
        d.setText((w.web.url().host() or '本地网页')+'\n'+cmd['name']+' → '+cmd['value']+'\n改变控件可能触发网站自动更新，继续吗？')
        d.setStandardButtons(QMessageBox.Yes|QMessageBox.No);d.setDefaultButton(QMessageBox.No)
        if not valid() or d.exec()!=QMessageBox.Yes or gen!=w.gen or not valid():return reply('已取消。')
        cmd.update(apply=True,kind=r['kind'])
        w.js(JS+'('+json.dumps(cmd)+')',cb)
    preview(w,JS+'('+json.dumps(cmd)+')',cb,valid)
    return True
from datetime import date,timedelta
def date_value(t):
    now=date.today()
    if t=='明天':return (now+timedelta(days=1)).isoformat()
    if re.fullmatch('下周[一二三四五六日]',t):return (now+timedelta(days=7-now.weekday()+'一二三四五六日'.index(t[-1]))).isoformat()
    m=re.fullmatch(r'下月(\d{1,2})[日号]',t)
    if m:
        try:return ((now.replace(day=28)+timedelta(days=4)).replace(day=int(m[1]))).isoformat()
        except ValueError:return t
    return t

def parse(t):
    if not t.startswith(('筛选 ','批量填写 ')):return
    actions=[]
    for piece in re.split('[，,；;]',t.split(' ',1)[1]):
        pair=re.fullmatch(r'\s*([^=＝]{1,60}?)\s*[=＝]\s*([^=＝]{1,120}?)\s*',piece)
        if not pair:return []
        actions.append(dict(name=pair[1],value=date_value(pair[2])))
    if len(actions)>12 or len({x['name'].lower() for x in actions})!=len(actions):return []
    return actions

# Reuse the same field lookup and constraints in preview and commit.
BATCH=r"""(args=>{
const run="""+JS+r""";
let rows=args.rows;
const preview=rows.map(x=>run({name:x.name,value:x.value}));
let err=preview.find(x=>!x.ready);
if(err)return err;
if(!args.apply)return {ready:true,kinds:preview.map(x=>x.kind)};
if(preview.some((x,i)=>x.kind!==args.kinds[i]))return {msg:'页面字段已改变，请重试。'};
let done=0;
for(let i=0;i<rows.length;i++){
 const x=rows[i],r=run({...x,apply:true,kind:args.kinds[i]});
 if(!r.ok)return {msg:'已执行 '+done+' 项，停止于 '+x.name+'。请核对页面。'};
 done++;
}
const bad=rows.filter(x=>!run({...x,verify:true}).ok);
return {ok:!bad.length,msg:bad.length?'部分值被页面重置，请核对 '+bad.map(x=>x.name).join('、'):'已核对 '+done+' 个字段。'};
})"""
def batch(w,rows,reply,valid):
    if not rows:return reply('请输入「筛选 车型=大型车，排序=价格从低到高」，每个字段只能出现一次。')
    gen=w.gen
    def cb(r):
        if not r:return reply('无法访问网页控件。')
        if not r.get('ready'):return reply(r['msg'])
        d=QMessageBox(w);d.setTextFormat(Qt.PlainText);d.setWindowTitle('弦音 · 确认筛选')
        d.setText((w.web.url().host() or '本地网页')+'\n\n'+'\n'.join(x['name']+' → '+x['value'] for x in rows)+'\n\n将依次修改以上控件，网站可能自动更新。')
        d.setStandardButtons(QMessageBox.Yes|QMessageBox.No);d.setDefaultButton(QMessageBox.No)
        if not valid() or d.exec()!=QMessageBox.Yes or gen!=w.gen or not valid():return reply('已取消。')
        def applied(result):
            if not result or not result.get('ok'):
                return reply('复核失败，'+(result or {}).get('msg','请核对页面。'))
            verify_later(w,rows,reply,valid,gen)
        w.js(BATCH+'('+json.dumps(dict(rows=rows,apply=True,kinds=r['kinds']))+')',applied)
    preview(w,BATCH+'('+json.dumps(dict(rows=rows))+')',cb,valid)

CHOICE=r"""(cmd=>{
 const visible=e=>e.getClientRects().length&&e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})&&!e.disabled&&!e.closest('[aria-disabled=true],[hidden],[inert],[aria-hidden=true]')
 const clean=s=>s.trim().replace(/\s+/g,' ').toLowerCase()
 const key=clean(cmd.key)
 const day=cmd.kind==='日期'
 const list=day?'[role=gridcell][data-id],[data-date]':'[role=option],[role=listbox] li,[role=radio],input[type=radio],button[type=button][aria-label="Increase adults"],button[type=button][aria-label="Decrease adults"]'
 const label=e=>e.labels?.[0]?.innerText||e.getAttribute('aria-label')||e.innerText||''
 const items=Array.from(document.querySelectorAll(list)).filter(e=>(visible(e)||(e.type==='radio'&&!e.disabled&&e.labels?.[0]&&visible(e.labels[0])&&!e.closest('[aria-disabled=true],[inert]')))&&!e.closest('a[href],button[type=submit]'))
 const hits=items.filter(e=>day?(e.dataset.date||e.dataset.id)===key:clean(label(e))===key)
 if(hits.length!==1)return {waiting:!hits.length,msg:hits.length?'匹配到多个选项，请手动选择。':'没有唯一可用的选项，请展开列表或日历再试。'}
 const el=hits[0],token=[el.id,el.getAttribute('role'),label(el),el.dataset.date,el.dataset.id].join('|')
 if(!cmd.token)return {token,label:label(el).slice(0,100)}
 if(cmd.token!==token)return {msg:'选项已变化，请重试。'}
 el.click()
 return {msg:'已点击 '+cmd.key+'，请核对网页显示。'}
})"""
def choose(w,kind,key,reply,valid):
    gen=w.gen
    args=dict(kind=kind,key=key)
    from PySide6.QtCore import QTimer
    attempts=0
    def cb(r):
        nonlocal attempts
        if gen!=w.gen or not valid():return
        if r and r.get('waiting') and attempts<15:
            attempts+=1
            QTimer.singleShot(160,lambda:w.js(CHOICE+'('+json.dumps(args)+')',cb) if gen==w.gen and valid() else None)
            return
        if not r or not r.get('token'):return reply((r or {}).get('msg','未读到选项。'))
        d=QMessageBox(w);d.setTextFormat(Qt.PlainText)
        d.setWindowTitle('弦音 · 选择网页选项')
        d.setText(w.web.url().host()+'\n'+key+'  '+r['label']+'\n选择后网站可能立即更新，继续吗？')
        d.setStandardButtons(QMessageBox.Yes|QMessageBox.No);d.setDefaultButton(QMessageBox.No)
        if not valid() or d.exec()!=QMessageBox.Yes or w.gen!=gen or not valid():return reply('已取消。')
        args['token']=r['token']
        w.js(CHOICE+'('+json.dumps(args)+')',lambda x:reply((x or {}).get('msg','页面已变化。')))
    w.js(CHOICE+'('+json.dumps(args)+')',cb)

