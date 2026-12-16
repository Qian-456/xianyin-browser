"""Short-lived targets in Qt's isolated JavaScript world. No clicks."""
import json
from itertools import count

_serial = count(10000)


def cancel(w):
    if getattr(w, '_guide', None):
        w._guide = None
        w.js("window.xyGuide?.dispose()")


def run(w, op, target, done, *, owner):
    if op == 'scan':
        w._guide = (owner, w.gen, next(_serial))
    elif op == 'clear':
        w._guide = None
    elif not getattr(w, '_guide', None) or w._guide[:2] != (owner, w.gen):
        return done(dict(status='stale'))
    token = w._guide
    args = json.dumps([op, target, token and token[2]])

    def result(data):
        if token is not getattr(w, '_guide', None):
            return done(dict(status='cancelled'))
        done(data or dict(status='unverified'))

    w.js(SCRIPT + '(' + args + ')', result)


SCRIPT = r"""(([op,target,prefix])=>{
 const selector='button,a[href],[role=button],[role=link],[role=menuitem],[role=tab]';
 const name=e=>(e.getAttribute('aria-label')||e.innerText||e.title||'').trim().replace(/\s+/g,' ').slice(0,60);
 function rect(e){
   if(!e.isConnected || !e.matches(selector) || e.isContentEditable ||
      e.closest('input,textarea,select,[inert],[aria-hidden=true],[aria-disabled=true],:disabled') ||
      !e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}))return;
   const r=e.getBoundingClientRect();
   if(r.width<4||r.height<4||r.left<0||r.top<0||r.right>innerWidth||r.bottom>innerHeight)return;
   if(e.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)))return r;
 }
 const old=window.xyGuide;
 if(op==='clear'){old?.dispose();return {status:'cleared'}}
 if(op==='scan'){
   old?.dispose();
   const items=[],entries=new Map();
   for(const e of document.querySelectorAll(selector)){
     if(!rect(e))continue;
     const label=name(e);
     if(!label)continue;
     const id=prefix+'-'+(items.length+1);
     entries.set(id,{e,label,href:e.href});
     items.push(id+' '+label);
     if(items.length===40)break;
   }
   const timer=setTimeout(()=>state.dispose(),45000);
   const state=window.xyGuide={entries,hide(){},dispose(){
     clearTimeout(timer);state.hide();entries.clear();
     if(window.xyGuide===state)delete window.xyGuide;
   }};
   return {status:items.length?'ok':'not_found',items};
 }
 const hit=old?.entries.get(target);
 if(!hit)return {status:'stale'};
 old.hide();
 const {e,label,href}=hit;
 const valid=()=>name(e)===label && href===e.href && rect(e);
 if(!valid())return {status:'stale'};
 for(const other of document.querySelectorAll(selector)){
   if(other!==e && name(other)===label && rect(other))return {status:'ambiguous'};
 }
 const box=document.createElement('div');
 box.setAttribute('aria-hidden','true');
 box.style.cssText='all:initial!important;position:fixed!important;display:block!important;pointer-events:none!important;z-index:2147483647!important;outline:3px solid #007cfa!important;box-shadow:0 0 0 5px white!important;border-radius:5px!important';
 document.documentElement.appendChild(box);
 const end=performance.now()+6000;
 let frame;
 old.hide=()=>{cancelAnimationFrame(frame);box.remove()};
 function draw(){
   const r=valid();
   if(!r||performance.now()>end||!box.isConnected){old.hide();return false}
   for(const k of ['left','top','width','height'])box.style.setProperty(k,r[k]+'px','important');
   frame=requestAnimationFrame(draw);
   return true;
 }
 return {status:draw()?'shown':'stale'};
})"""
