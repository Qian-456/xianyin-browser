const $=id=>document.getElementById(id);
let target, structure;
async function inspect() {
  const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
  if(!tab?.url?.startsWith('https:'))throw Error();
  const url=new URL(tab.url);
  if(url.username||url.password)throw Error();
  await chrome.scripting.executeScript({target:{tabId:tab.id},files:['structure.js']});
  const [frame]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>{
    if(document.querySelector('input[type=password],input[autocomplete=one-time-code]') ||
       /captcha|verify you are human|solve the challenge|人机验证|安全验证/i.test(document.body.innerText.slice(0,2500)))return '';
    return pageStructure();
  }});
  target={tabId:tab.id,documentIds:[frame.documentId]};
  structure=frame.result;
  if(!structure)throw Error();
  $('data').textContent=structure;
  $('send').disabled=false;
}
$('send').onclick=async()=>{
  $('send').disabled=true;
  $('status').textContent='请保持打开，在弦音通话中说出对 Chrome 的要求。等待 45 秒。';
  try {
    const {command}=await chrome.runtime.sendNativeMessage('org.xianyin.reader',{structure});
    if(!command)throw Error();
    const row=structure.split('\n').find(x=>x.startsWith('#'+command.id+' '));
    if(!row)throw Error();
    $('status').textContent=row+' → '+command.action;
    $('apply').hidden=false;
    $('apply').onclick=async()=>{
      $('apply').hidden=true;
      try {
        const [frame]=await chrome.scripting.executeScript({target,func:c=>pageStructure(c),args:[command]});
        $('status').textContent=frame.result==='dispatched_check_result'?'已发出操作，请核对下方新结构。':'页面已变化，请重新查看。';
        await inspect();
      }catch{ $('status').textContent='页面已变化，请重新打开扩展。'; }
    };
  }catch{ $('status').textContent='连接结束。请检查弦音的 Chrome 接收开关和本机注册。'; }
};
inspect().catch(()=>{$('status').textContent='当前页面受限或没有可读取的结构。';});
