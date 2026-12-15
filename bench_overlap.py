"""Explicit experiment. Only fixed local fixtures, no mic, no BU tasks."""
import os, sys, time, threading, json, statistics
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
os.environ['XY_TEST_PROFILE']='XYOverlapLocal'
from live_web import w, wait, js, QUrl
from PySide6.QtNetwork import QNetworkRequest, QNetworkAccessManager, QNetworkProxy
from planning_model import api_key, MODEL
from plan_overlap import Overlap, Scope

class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        if not self.path.startswith('/list/'):
            self.send_error(404);return
        time.sleep(int(self.path.split('/')[2])/1000)
        self.send_response(200)
        self.send_header('Content-Type','text/html;charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(b'<main><h1>Local offers</h1><p>Offer name, price and average rating</p><table><tr><td>Maple</td><td>130</td><td>4.8</td></tr><tr><td>Oak</td><td>96</td><td>4.2</td></tr></table></main>')

def elapsed(start):return round((time.perf_counter()-start)*1000)
def until(test):
    start=time.perf_counter()
    while not test():
        if elapsed(start)>16000:raise TimeoutError('trial deadline')
        wait(5)

def launch(goal,accept,record):
    req=QNetworkRequest(QUrl('https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions'))
    req.setAttribute(QNetworkRequest.RedirectPolicyAttribute,QNetworkRequest.ManualRedirectPolicy)
    req.setTransferTimeout(5000)
    req.setRawHeader(b'Authorization',b'Bearer '+key.encode())
    req.setRawHeader(b'Content-Type',b'application/json')
    msg='只输出 JSON {"metric":"price_min"} 或 {"metric":"rating_max"}，为商品表选择下一步只读核验目标。'
    body=dict(model=MODEL,temperature=0,enable_thinking=False,max_tokens=40,
              response_format={'type':'json_object'},messages=[dict(role='system',content=msg),dict(role='user',content=goal)])
    start=time.perf_counter()
    reply=net.post(req,json.dumps(body).encode())
    def done():
        record['plan_ms']=elapsed(start)
        record['network']=reply.error().name
        try:
            data=json.loads(bytes(reply.readAll()))
            usage=data['usage']
            record.update(inp=usage['prompt_tokens'],out=usage['completion_tokens'])
            accept(json.loads(data['choices'][0]['message']['content'])['metric'])
        except (KeyError,IndexError,ValueError,TypeError):
            accept('invalid')
        reply.deleteLater()
    reply.finished.connect(done)
    return reply.abort

def run(mode,delay,index):
    goal,expected=[('打开商品列表，找最便宜的商品','Oak'),('打开商品列表，找评分最高的商品','Maple')][index%2]
    url=f'http://127.0.0.1:{server.server_port}/list/{delay}/{index}/{mode}'
    scope=Scope(index,id(w.web),url,0)
    result={}
    voice=w.voice.voice
    voice.deliver=lambda cid,d:result.update(d)
    r=dict(mode=mode,delay=delay,index=index)
    start=time.perf_counter()
    def plan():slot.start(scope,lambda f:launch(goal,f,r))
    if mode=='before':
        plan();until(lambda:slot.value is not None)
    voice.begin(str(index))
    r['dispatch_ms']=elapsed(start)
    voice.go(QUrl(url))
    if mode in ('overlap','bounded'):plan()
    until(lambda:bool(result))
    r['page_ms']=elapsed(start)
    if mode=='after':plan()
    if mode not in ('direct','bounded'):until(lambda:slot.value is not None)
    current=Scope(index,id(w.web),w.web.url().toString(),0)
    metric=slot.consume(current,result.get('status'),{'price_min','rating_max'})
    r['hint_used']=metric is not None
    if mode=='direct' or (mode=='bounded' and not metric):
        metric='price_min' if '最便宜' in goal else 'rating_max'
    assert current==scope and result.get('status')=='loaded',result.get('status')
    rows=js(w.web,'[...document.querySelectorAll("tr")].map(t=>[...t.cells].map(c=>c.innerText))')
    name=(min(rows,key=lambda t:float(t[1]))[0] if metric=='price_min' else
          max(rows,key=lambda t:float(t[2]))[0] if metric=='rating_max' else None)
    r.update(total_ms=elapsed(start),ok=name==expected)
    print(json.dumps(r),flush=True)
    return r

if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',0),Fixture)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    slot=Overlap();net=QNetworkAccessManager(w)
    net.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
    try:
        key=api_key()
        if not key:raise SystemExit('DASHSCOPE_API_KEY required')
        # Dedicated test profile. ResearchPage deliberately disallows loopback fixtures.
        w.pages.add(start=False)
        wait(350)
        print('MODEL',MODEL,flush=True)
        run('direct',0,0)
        if not run('overlap',0,0)['ok']:raise SystemExit('warmup failed')
        modes=['direct','before','overlap','after','bounded']
        for i in range(8):
            delay=[100,1200,1200,100][i%4]
            offset=i//2
            for mode in modes[offset:]+modes[:offset]:
                run(mode,delay,i+1)
    finally:
        slot.invalidate()
        server.shutdown()
        w.shutdown();w.close()
