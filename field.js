(cmd=>{
const box=e=>e.getBoundingClientRect(), visible=(e,r)=>r.left>=0&&r.top>=0&&r.bottom<=innerHeight&&r.right<=innerWidth&&r.width>5&&r.height>=8&&r.width<=660&&r.height<=110&&getComputedStyle(e).visibility==='visible'&&e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
const banned='input,textarea,select,[contenteditable="true"],[role="textbox"],iframe,video';
if(window.stopPick) window.stopPick();
if(cmd.pick){
 window.selected=null;
 let ghost=document.createElement('div');
 ghost.style.cssText='position:fixed;pointer-events:none;z-index:2147483647;background:rgba(15,150,146,.11);outline:2px solid #0e998f;border-radius:5px';
 document.documentElement.appendChild(ghost);
 function move(evt){const r=box(evt.target);Object.assign(ghost.style,{left:r.left+'px',top:r.top+'px',width:r.width+'px',height:r.height+'px'})}
 function stop(){ghost.remove(); for(let [k,f] of events) window.removeEventListener(k,f,true);window.stopPick=null}
 function cancel(evt){if(evt.key==='Escape'){window.selected={error:'已取消选取'};stop()}}
 function swallow(evt){evt.preventDefault();evt.stopImmediatePropagation()}
 function pick(evt){
  swallow(evt);stop();let e=evt.target;
  if(e.closest(banned)||!visible(e,box(e))){window.selected={error:'请选择完整可见的单行文本或数字'};return}
  let cls=Array.from(e.classList).find(v=>/^[a-zA-Z_][\w-]{1,55}$/.test(v)&&!/\d{4}/.test(v));
  let sel=cls?'.'+CSS.escape(cls):e.localName;
  let p=e;
  for(let i=0;i<5&&p.parentElement;i++){
    p=p.parentElement;
    let c=Array.from(p.classList).find(v=>/^[A-Za-z_][\w-]{1,55}$/.test(v)&&!/\d{4}/.test(v));
    if(c && document.querySelectorAll('.'+CSS.escape(c)+' '+sel).length>1){sel='.'+CSS.escape(c)+' '+sel;break}
  }
  if(!cls && !sel.includes(' ')){
    let a=e, path=[];
    for(let i=0;i<6&&a.parentElement;i++){path.unshift(a.localName+':nth-child('+(1+Array.from(a.parentElement.children).indexOf(a))+')');a=a.parentElement}
    sel=path.join('>');
  }
  window.selected={sel,ratio:box(e).height/innerHeight}
 }
 const events=[['mousemove',move],['click',pick],['keydown',cancel],['pointerdown',swallow],['mousedown',swallow],['mouseup',swallow]];
 for(let [k,f] of events)window.addEventListener(k,f,true);window.stopPick=stop;return true
}
if(cmd.stop)return true;
let items=[];
for(const e of Array.from(document.querySelectorAll(cmd.sel)).slice(0,400)){
 let r=box(e);if(!visible(e,r)||e.closest(banned))continue;
 let a=e.parentElement,label='';
 for(let j=0;j<6&&a;j++,a=a.parentElement){
  let head=a.querySelector('h1,h2,h3,h4,[class*="job-name"],[class*="title"],a[href*="job_detail"]');
  if(head&&!head.contains(e)&&head!==e){label=head.innerText.trim().split('\n')[0].slice(0,45);break}
 }
 items.push({label,text:(e.innerText||'').trim().slice(0,80),rect:[r.left/innerWidth,r.top/innerHeight,r.width/innerWidth,r.height/innerHeight]});
 if(items.length>=30)break
}
return items
})

