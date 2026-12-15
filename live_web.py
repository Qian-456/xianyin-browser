import os
from app import *
from PySide6.QtCore import QEventLoop,QSettings
import companion,browser_tabs,form_controls as fc,datetime
D=ROOT/'osworld'/'live';D.mkdir(parents=True,exist_ok=True)
app=QApplication(['live','-platform','offscreen']);app.setApplicationName(os.environ.get('XY_TEST_PROFILE','XYPublicLive'))
companion.QSettings=browser_tabs.QSettings=lambda *a:QSettings(str(D/'public.ini'),QSettings.IniFormat)
s=companion.QSettings();s.setValue('speak',False);s.setValue('ready',True)
w=Browser();w.show()
def wait(ms):
 loop=QEventLoop();QTimer.singleShot(ms,loop.quit);loop.exec()
def task(code):
 return json.loads(next((ROOT/'osworld/public/examples/chrome').glob(code+'*.json')).read_bytes())
def home(code):
 return next(i['parameters']['urls_to_open'][0] for i in task(code)['config'] if 'urls_to_open' in i['parameters'])
def js(v,expr):
 out=[];v.page().runJavaScript('JSON.stringify(('+expr+')??null)',1,out.append)
 for _ in range(100):
  if out:break
  wait(15)
 return json.loads(out[0]) if out and out[0] else None
snap=r"""({url:location.origin+location.pathname,title:document.title,text:document.body?.innerText.trim().slice(0,300),len:document.body?.innerText.length,fields:[...document.querySelectorAll('input,select,[role=combobox]')].filter(e=>e.getClientRects().length&&e.type!=='password').slice(0,22).map(e=>[e.type,e.id,e.name,e.placeholder,e.getAttribute('aria-label')]),links:[...document.links].filter(e=>e.protocol==='https:').map(e=>[e.textContent.trim().replace(/\s+/g,' ').slice(0,70),e.origin+e.pathname]).slice(0,700)})"""
def start(url):
 assert url.startswith('https://')
 v=w.pages.add(None,False);v.events=[];v.begin=time.perf_counter()
 v.page().loadingChanged.connect(lambda e:v.events.append([e.status().name,e.errorCode(),e.errorString()[:70]]))
 v.setUrl(QUrl(url));return v
def elapsed(v):return round(time.perf_counter()-v.begin,2)
def end(v):w.pages.close(w.pages.stack.indexOf(v));wait(50)
def save(name,data):(D/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf8')
def inspect(codes):
 for n in range(0,len(codes),3):
  active={c:start(home(c)) for c in codes[n:n+3]}
  while active:
   wait(400)
   for c,v in list(active.items()):
    d=js(v,snap) or {}
    if elapsed(v)<22 and (elapsed(v)<4 or (not d.get('len') and v.page().isLoading()) or (d.get('len',0)<300 and elapsed(v)<10)):continue
    d.update(events=v.events,seconds=elapsed(v),entry=home(c))
    save('probe-'+c,d);print(c,d['seconds'],ascii(d.get('title',''))[:80],d.get('len'),len(d.get('fields',[])),flush=True)
    end(v);del active[c]
if __name__=='__main__':
 try:inspect(sys.argv[1:])
 finally:w.shutdown();w.close()


