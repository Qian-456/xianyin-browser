"""Browser navigation and explicit, previewable controls for both voice providers."""
import json,re
from hashlib import sha256
from PySide6.QtCore import QTimer,QUrl
from urllib.parse import unquote
import form_controls as fc
from replanner import PROBE
from page_evidence import RANK_LINKS

LINKS=r"""Array.from(document.links).filter(a=>a.protocol==='https:'&&!a.username&&!a.password&&!a.hasAttribute('download')&&a.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})&&!a.closest('[inert],[aria-hidden=true]')).map(a=>[(a.innerText||a.getAttribute('aria-label')||a.title||a.querySelector('img')?.alt||'').replace(/\s+/g,' ').trim().slice(0,120),a.href]).filter(x=>x[0]&&x[1].length<=2048).slice(0,600)"""
CHECK = "(() => {const page = " + PROBE + "; return page.state && page.state !== 'empty' ? 'blocked' : (page.state || 'loaded')})()"
CHOICES=r"""[...document.querySelectorAll('[role=option],[role=radio],input[type=radio],[role=gridcell][data-id],[data-date],button[aria-label="Increase adults"],button[aria-label="Decrease adults"]')].filter(e=>!e.disabled&&!e.closest('[aria-hidden=true],[inert],[aria-disabled=true]')&&(e.offsetWidth||e.labels?.[0]?.offsetWidth)).map(e=>e.dataset.date||e.dataset.id||e.labels?.[0]?.innerText||e.getAttribute('aria-label')||e.innerText).filter(Boolean).slice(0,60).join(' / ').slice(0,800)"""
PRIORITY_LINKS=LINKS.replace('.map(a=>[', '.map(a=>[a,('+RANK_LINKS+')(a)]).sort((a,b)=>a[1]-b[1]).map(([a])=>[')
def safe(u):
    return (u.isValid() and u.scheme()=='https' and bool(u.host()) and not u.userInfo()
            and not re.search(r'(?i)(?:^|[/?&=._-])(?:logout|signout|delete|unsubscribe|purchase|pay-now|confirm-order|remove-account|注销|退订|删除|付款)(?:$|[/?&=._-])',unquote(u.toString())))
def norm(s):
    return ' '.join(s.split()).casefold()
def resolve(items,key):
    key=norm(key)
    hits={u:n for n,u in items if key in norm(n)}
    exact={u:n for u,n in hits.items() if key==norm(n)}
    hits=exact or hits
    if not hits:return 'not_found',None
    if len(hits)!=1:return 'ambiguous',None
    url=QUrl(next(iter(hits)))
    if not safe(url):return 'restricted',None
    return 'ok',url
def menu_link(key):
    # Only exact labels on ordinary same-origin anchors; no script handlers.
    return """(()=>{const label="""+json.dumps(norm(key))+r""";
    const urls=[...document.links].filter(a=>a.origin===location.origin&&a.protocol==='https:'&&!a.hasAttribute('download')&&!a.hasAttribute('onclick')&&!a.closest('[inert],[aria-disabled=true],form')&&a.pathname!==location.pathname&&a.textContent.trim().replace(/\s+/g,' ').toLowerCase()===label);
    return urls.slice(0,24).map(a=>[label,a.href])})()"""
def follow(w,key,ok,fail):
    if not key.strip():return fail('not_found')
    gen=w.gen
    def probe(left):
        if gen!=w.gen:return
        def found(items):
            status,url=resolve(items or [],key)
            if url:return ok(url)
            if status=='not_found' and left<=3:
                def fallback(items):
                    state,u=resolve(items or [],key)
                    if u:return ok(u)
                    if state=='not_found' and left:QTimer.singleShot(400,lambda:probe(left-1))
                    else:fail(state)
                return w.js(menu_link(key),fallback)
            if status=='not_found' and left:QTimer.singleShot(350,lambda:probe(left-1))
            else:fail(status)
        w.js(LINKS,found)
    probe(5)
def link_id(src,dst):
    return sha256((src.toString()+'\n'+dst.toString()).encode()).digest()

def remember_link(w,route):
    if not route or not w.assistant.remember.isChecked():return
    src,dst=route
    if not safe(src) or not safe(dst) or w.web.url()!=dst or src==dst:return
    memory=getattr(w,'_link_memory',{})
    key=link_id(src,dst)
    memory.pop(key,None)
    memory[key]=True
    if len(memory)>64:memory.pop(next(iter(memory)))
    w._link_memory=memory

def controls(w,raw):
    if not raw:return {}
    links,fields,choices=raw
    src=w.web.url()
    memory=getattr(w,'_link_memory',{}) if w.assistant.remember.isChecked() else {}
    seen=set()
    labels=[]
    for label,href in links:
        url=QUrl(href)
        if not safe(url) or (label,href) in seen:continue
        seen.add((label,href))
        labels.append((link_id(src,url) in memory,label))
    labels.sort(key=lambda x:not x[0])
    return {k:v for k,v in dict(fields=fields[:450],choices=choices[:250],
        links=' / '.join(n for _,n in labels[:35])[:520]).items() if v}

from pathlib import Path
STRUCTURE=(Path(__file__).parent/'chrome'/'structure.js').read_text(encoding='utf8')
def structure(command=None):
    return '('+STRUCTURE+' )('+json.dumps(command)+')'

def inspect(w,reply):
    def render(raw):
        if not raw:return reply('没有可用控件。')
        data=controls(w,raw[:3])
        if len(raw)>3 and raw[3]:data={'structure':raw[3],**data}
        names={'structure':'结构','fields':'字段','choices':'候选或日期','links':'链接'}
        reply('\n\n'.join(names[k]+' · '+s for k,s in data.items()) or '没有可用控件。')
    w.js('['+PRIORITY_LINKS+','+fc.JS+'({}).msg,'+CHOICES+','+structure()+']',render)
def check(w,reply,left=5):
    def done(s):
        if s=='empty' and left:QTimer.singleShot(300,lambda:check(w,reply,left-1))
        else:reply(s or 'failed')
    w.js(CHECK,done)


SUMMARY=r"""(()=>{const text=document.body?.innerText||'';
const result={};
if(/^(www\.)?2048\.org$/.test(location.hostname)){
 const cells=document.querySelectorAll('.grid-cell').length;
 const tiles=[...document.querySelectorAll('.game-container .tile-container *')].filter(e=>e.childElementCount===0&&e.offsetWidth&&/^\d+$/.test(e.innerText?.trim())).map(e=>Number(e.innerText)).slice(0,16);
 result.game=cells===16&&tiles.length>0?'board_visible':'not_ready';
 result.tiles=tiles;
}
if(location.hostname==='play2048.co'&&text.includes('Something went wrong while starting'))result.game='startup_error';
return result})()"""
def observe(w,cb):
    gen=w.gen
    def inspected(status):
        if status!='loaded':return cb({'status':status})
        def run(left):
            if gen!=w.gen:return
            def got(obj):
                if (obj or {}).get('game')=='not_ready' and left:
                    QTimer.singleShot(380,lambda:run(left-1));return
                result=dict(status=status,**(obj or {}))
                if w.assistant.auto.isChecked():
                    inspect(w,lambda s:cb(dict(result,controls=s[:1300])) if w.assistant.auto.isChecked() else cb(result))
                else:cb(result)
            w.js(SUMMARY,got)
        run(5)
    check(w,inspected)
def describe(d):
    if d.get('game')=='board_visible':
        return '棋盘已显示，读到 '+str(len(d['tiles']))+' 个数字块。可直接用方向键操作。'
    if d.get('game') in ('not_ready','startup_error'):return '网页已打开，但尚未确认棋盘可用。'
    if d['status']=='blocked':return '网站正在验证或拒绝访问。'
    if d['status']!='loaded':return '暂未读到页面。'
    return ''

