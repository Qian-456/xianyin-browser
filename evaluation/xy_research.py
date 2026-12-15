"""Keep the real Xianyin window & temporary research page on the Qt main thread."""
import json, time, tempfile, queue, re
from concurrent.futures import ThreadPoolExecutor, Future
from urllib.parse import quote_plus
from replay_plan import public, script, PROBE, classify, allowed
from app import Browser, QApplication, QUrl, QTimer
from PySide6.QtCore import QEventLoop, QSettings
from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor
from compact_loop import overlaps
from specialists import is_challenge
import companion,browser_tabs

class PublicOnly(QWebEngineUrlRequestInterceptor):
    blocked=()
    def interceptRequest(self,info):
        u=info.requestUrl()
        if bytes(info.requestMethod()) not in (b'GET',b'HEAD') or u.scheme()!='https' or overlaps(u.toString(),self.blocked):
            info.block(True)
        elif info.resourceType().name=='ResourceTypeMainFrame' and not allowed(u.toString()):
            info.block(True)

def wait(ms):
    loop=QEventLoop()
    QTimer.singleShot(ms,loop.quit)
    loop.exec()

class Xianyin:
    def __init__(self):
        self.temp=tempfile.TemporaryDirectory()
        self.app=QApplication(['XYResearch','-platform','offscreen'])
        self.app.setApplicationName('XYResearch'+self.temp.name.split('\\')[-1])
        companion.QSettings=browser_tabs.QSettings=lambda *a:QSettings(self.temp.name+'/settings.ini',QSettings.IniFormat)
        settings=companion.QSettings()
        settings.setValue('speak',False);settings.setValue('ready',True)
        self.w=Browser()
        self.w.show()
        self.v=None
        self.jobs=queue.Queue()
        wait(300)
    def js(self,expression):
        out=[]
        self.v.page().runJavaScript('JSON.stringify('+expression+')',1,out.append)
        for _ in range(100):
            if out:break
            wait(15)
        return json.loads(out[0]) if out and out[0] else {}
    def visit(self,kind,value,blocked):
        search=kind=='search'
        url='https://www.bing.com/search?q='+quote_plus(value) if search else value
        if not allowed(url) or not public.public_url(url):return 'restricted',url,'',[]
        if self.v is not None:
            self.w.pages.close(self.w.pages.stack.indexOf(self.v))
        self.v=self.w.pages.add(None,False,research=True)
        self.guard=PublicOnly(self.v)
        self.guard.blocked=tuple(blocked)
        self.v.page().profile().setUrlRequestInterceptor(self.guard)
        self.v.setUrl(QUrl(url))
        wait(500)
        deadline=time.monotonic()+15
        state='empty'
        while time.monotonic()<deadline:
            here=self.v.url().toString()
            dom=self.js('({href:location.href,ready:document.readyState})')
            if not dom or dom['ready']=='loading' or QUrl(dom['href'])!=self.v.url() or not here.startswith('https://'):
                wait(300);continue
            if is_challenge(here):return 'challenge',url,'',[]
            if not public.public_url(here):return 'restricted',url,'',[]
            if search and self.v.url().host() not in ('www.bing.com','cn.bing.com','bing.com'):
                return 'restricted',url,'',[]
            d=self.js(PROBE.replace('/*CHECK*/',public.EXTRACT if search else ''))
            state=classify(getattr(self.v,'xy_http',0),True,d)
            if state=='failed':return state,url,'',[]
            if state in ('login','denied','challenge'):return state,url,'',[]
            if state=='loaded':
                if search:
                    data=public.snapshot(d)
                    if data['links'] and self.v.url().toString()==here:return state,here,data['text'],[(u,t) for t,u in data['links']]
                else:
                    data=self.js('('+script.replace('>=18','>=150').replace('10000','50000')+')()')
                    if 'google.com/maps/' in here:
                        cards=self.js("Array.from(document.querySelectorAll('a[href*=\"/maps/place/\"]')).filter(a=>a.getClientRects().length).slice(0,20).map(a=>[a.href,a.getAttribute('aria-label')||a.innerText])")
                        if cards:data['links']=cards+data['links']
                        if '/dir/' in here and not re.search(r'\b(?:mi|km|miles)\b',data.get('text','')):
                            wait(350);continue
                    if len(data.get('text',''))>180 and self.js('location.href')==dom['href']:
                        return state,here,data['text'],data['links']
            wait(400)
        self.v.stop()
        return 'empty',url,'',[]
    def request(self,*args):
        f=Future()
        self.jobs.put((f,args))
        return f.result()
    def run(self,work):
        try:
            with ThreadPoolExecutor(1) as pool:
                job=pool.submit(work)
                while not job.done():
                    wait(30)
                    if self.jobs.empty():continue
                    future,args=self.jobs.get()
                    try:future.set_result(self.visit(*args))
                    except Exception as exc:future.set_exception(exc)
                return job.result()
        finally:
            self.w.shutdown();self.w.close()
            self.temp.cleanup()

if __name__=='__main__':
    window=Xianyin()
    def check():
        status,_,text,links=window.request('search','Python programming documentation',[])
        print(type(window.v.page()).__name__,status,len(text),len(links))
    window.run(check)
