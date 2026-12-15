// Executed only in an ephemeral BU simulator profile. Observe rendered controls only.
(cmd => {
  const origin="https://browser-use.github.io/stress-tests/challenges/";
  const valid=d=>d.URL.startsWith(origin);
  if(!valid(document))return {status:"restricted"};
  const roots=[],text=[],visible=e=>e.getClientRects().length&&e.checkVisibility({checkVisibilityCSS:true});
  function collect(root) {
    if(roots.includes(root))return;
    roots.push(root);
    const d=root.ownerDocument||root;
    if(root.body)text.push(root.body.innerText.slice(0,2600));
    else text.push(Array.from(root.children).filter(visible).map(e=>e.innerText).join(' ').slice(0,2000));
    for(const el of root.querySelectorAll('*')) {
      if(el.shadowRoot&&visible(el))collect(el.shadowRoot);
      if(el.tagName==='IFRAME'&&visible(el)) {
        const sub=el.contentDocument;
        if(sub&&valid(sub)&&sub.body)collect(sub);
      }
    }
  }
  collect(document);
  const body=text.join('\n');
  if(/captcha|human verification|verify you are human|验证码/i.test(body+" "+location.pathname))return {status:"manual"};
  const all=sel=>roots.flatMap(r=>Array.from(r.querySelectorAll(sel)));
  const inputs=all('select,input,textarea,[contenteditable=true]').filter(e=>!e.disabled&&!e.readOnly&&
    !['hidden','submit','button','reset','password','image'].includes(e.type)&&(visible(e)||e.type==='file'));
  const norm=s=>String(s||'').replace(/\s+/g,' ').trim().slice(0,125);
  const kind=e=>e.isContentEditable?'editable':e.type;
  const nearbyLabel=e=>e.closest('[role=group],.form-group,.field')?.querySelector('label')?.innerText||e.parentElement?.previousElementSibling?.innerText;
  const info=(e,id)=>({id,type:kind(e),label:norm(e.labels?.[0]?.innerText||e.getAttribute('aria-label')||e.placeholder||e.name||e.id||nearbyLabel(e)||e.parentElement?.innerText),
    hint:e.placeholder||e.getAttribute('data-placeholder')||undefined,
    name:e.name||e.id,group:e.type==='radio'?(e.name||e.closest('fieldset,[role=radiogroup]')?.id||'unnamed'):undefined,required:e.required||e.getAttribute('aria-required')==='true',
    options:e.options?Array.from(e.options).filter(o=>o.value&&!o.disabled).map(o=>o.text.trim()).slice(0,15):undefined,
    value:e.type==='file'?(e.files.length?'attached':''):e.isContentEditable?norm(e.innerText):norm(e.value),
    checked:e.checked,invalid:e.validity&&!e.validity.valid,min:e.min||undefined,max:e.max||undefined});
  const fields=inputs.map(info);
  const snapshot=()=>({status:'observed',text:body,fields:inputs.map(info)});
  if(cmd.action==='observe')return snapshot();
  if(cmd.action==='openOption'){
    const input=inputs[cmd.id];
    const box=input?.parentElement?.querySelector('[role=combobox],[aria-haspopup=listbox]')||input;
    if(!box||!visible(box))return {status:'unavailable'};
    const w=box.ownerDocument.defaultView;
    box.focus();
    box.dispatchEvent(new w.MouseEvent('mousedown',{button:0,bubbles:true,cancelable:true,view:w}));
    return {status:'opened'};
  }
  if(cmd.action==='selectOption'){
    const options=all('[role=option]').filter(e=>visible(e)&&norm(e.innerText).toLowerCase()===cmd.value.toLowerCase());
    if(options.length===1)options[0].click();
    return {status:options.length===1?'selected':'ambiguous'};
  }
  if(cmd.action==='options'){
    return {options:all('[role=option]').filter(visible).map(e=>norm(e.innerText))};
  }
  if(cmd.action==='submit'){
    const buttons=all('button[type=submit],input[type=submit],form button:not([type])').filter(e=>visible(e)&&!e.disabled);
    if(buttons.length!==1||inputs.some(e=>e.willValidate&&!e.validity.valid))return {status:'preflight_failed'};
    buttons[0].click();
    return {status:'clicked'};
  }
  if(cmd.action==='slider'){
    const sliders=inputs.filter(e=>e.type==='range');
    if(sliders.length!==1)return {status:'unavailable'};
    const e=sliders[0];e.scrollIntoView({block:'center'});
    const r=e.getBoundingClientRect();
    return {status:'range',x:r.x+7,y:r.y+r.height/2,end:r.right-2};
  }
  if(cmd.action!=='fill'||JSON.stringify(fields.map(f=>[f.type,f.name]))!==JSON.stringify(cmd.signature))return {status:'stale'};
  const combos=[],errors=[];
  for(const [id,e] of inputs.entries()){
    const v=String(cmd.values[String(id)]??'').trim().slice(0,200);
    if(!e.isConnected||!valid(e.ownerDocument))return {status:'stale'};
    const w=e.ownerDocument.defaultView;
    const notify=()=>{for(const name of ['input','change','keyup'])e.dispatchEvent(new w.Event(name,{bubbles:true,composed:true}))};
    if(e.type==='file'){
      const transfer=new w.DataTransfer(),image=/image|png|picture|photo|avatar/i.test(e.accept+' '+fields[id].label+' '+fields[id].name);
      const blob=image?Uint8Array.from(atob(cmd.png),c=>c.charCodeAt(0)):'Synthetic test attachment';
      transfer.items.add(new w.File([blob],image?'fixture.png':'fixture.txt',{type:image?'image/png':'text/plain'}));
      e.files=transfer.files;notify();continue;
    }
    if(e.type==='checkbox'||e.type==='radio'){
      if(!e.checked&&(/^(yes|true|1|on|checked)$/i.test(v)||(v&&v===e.value)))e.click();
      continue;
    }
    if(!v)continue;
    e.focus();
    if(!e.options&&(e.getAttribute('role')==='combobox'||e.parentElement?.querySelector('[role=combobox],[aria-haspopup=listbox]'))){combos.push({id,value:v});continue;}
    if(e.isContentEditable){e.textContent=v;e.dispatchEvent(new w.InputEvent('input',{bubbles:true,data:v,inputType:'insertText'}));}
    else{
      let value=v;
      if(e.type==='text'&&/^mm[\/-]dd[\/-]yyyy/i.test(e.placeholder)&&/^\d{4}-\d{2}-\d{2}$/.test(v)){
        const [year,month,day]=v.split('-');value=[month,day,year].join(e.placeholder[2]);
      }
      if(e.options){
        const opts=Array.from(e.options).filter(o=>!o.disabled&&o.value&&[o.text.trim().toLowerCase(),o.value.toLowerCase()].includes(v.toLowerCase()));
        if(opts.length!==1){errors.push(id);continue;}
        value=opts[0].value;
      }
      const set=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value')?.set;
      if(set)set.call(e,value);else e.value=value;
    }
    notify();e.blur();
  }
  // The fixture has no user preference. Supply one synthetic choice if the framework dropped it.
  const radios=inputs.filter(e=>e.type==='radio');
  for(const e of radios)if(!radios.some(other=>fields[inputs.indexOf(other)].group===fields[inputs.indexOf(e)].group&&other.checked))e.click();
  return {status:'filled',combos,errors};
})
