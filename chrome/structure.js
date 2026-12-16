// Shared isolated-world reader. No form values, URLs or HTML in the snapshot.
function pageStructure(command) {
  const clean = s => (s || '').replace(/\s+/g,' ').trim().slice(0,36);
  const visible = e => e.checkVisibility({checkVisibilityCSS:true,checkOpacity:true}) &&
    !e.closest('[hidden],[inert],[aria-hidden=true],[contenteditable],textarea,[role=textbox]') &&
    e.getClientRects().length;
  const nodes = new Map(), lines = [];
  const snapshot = crypto.getRandomValues(new Uint32Array(1))[0].toString(36);
  const query = 'h1,h2,h3,button,a[href],summary,select,input,canvas,iframe,[role],table,td,th';
  for (const e of Array.from(document.querySelectorAll(query)).slice(0,1500)) {
    if (e.querySelector('input,textarea,select,[contenteditable],[role=textbox]') && !e.matches('select')) continue;
    if (!visible(e) || e.matches('input[type=password],input[type=hidden],[autocomplete*=password],[autocomplete=one-time-code]')) continue;
    const rect=e.getBoundingClientRect();
    if (rect.bottom<=0 || rect.top>=innerHeight || rect.right<=0 || rect.left>=innerWidth) continue;
    const kind=clean(e.getAttribute('role') || e.localName);
    const disabled=e.matches(':disabled') || !!e.closest('[aria-disabled=true]');
    const name=clean(e.getAttribute('aria-label') || e.labels?.[0]?.innerText ||
      (e.matches('input,select,table,iframe,canvas,[role=grid],[role=listbox],[role=application]')?'':e.innerText));
    const state=['selected','expanded','checked','pressed'].filter(k=>e.hasAttribute('aria-'+k))
      .map(k=>k+'='+e.getAttribute('aria-'+k)).join(' ');
    let actions=[];
    if (!disabled && !e.closest('form,a,[contenteditable]')) {
      if (e.matches('details > summary')) actions=[e.parentElement.open?'collapse':'expand'];
      if (e.matches('[role=tab][aria-selected=false]:not([type=submit])') && e.closest('[role=tablist]')) actions=['activate'];
      if (e.matches('[role=grid],[role=listbox],[role=application]') && e.contains(document.activeElement))
        actions=['left','right','up','down'];
    }
    const label=[kind,name,Math.round(rect.x)+','+Math.round(rect.y),state,disabled?'disabled':'',actions.join('/')].filter(Boolean).join(' ');
    const id=snapshot+'-'+nodes.size;
    nodes.set(id,{e,label,actions});
    lines.push((actions.length?'#'+id+' ':'')+label);
    if (lines.length>=40 || lines.join('\n').length>=1050) break;
  }
  if (!command) {
    globalThis.__xyPage={nodes,time:performance.now(),url:location.href};
    return lines.join('\n').slice(0,1100);
  }
  const old=globalThis.__xyPage;
  delete globalThis.__xyPage;
  const item=old?.nodes.get(command.id);
  if (!item || old.url!==location.href || performance.now()-old.time>60000 ||
      !item.actions.includes(command.action) ||
      ![...nodes.values()].some(n=>n.e===item.e && n.label===item.label)) return 'stale';
  const e=item.e, r=e.getBoundingClientRect();
  if (!e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))) return 'covered';
  if (['expand','collapse','activate'].includes(command.action)) e.click();
  else {
    const key='Arrow'+command.action[0].toUpperCase()+command.action.slice(1);
    const focus=document.activeElement;
    for (const type of ['keydown','keyup']) focus.dispatchEvent(new KeyboardEvent(type,{key,code:key,bubbles:true}));
  }
  return 'dispatched_check_result';
}
