import os
os.environ['XY_TEST_PROFILE']='XYReplanLocal'
from live_web import *
import public_queries as rp
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import threading
hits=[]
class H(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
    hits.append(self.path)
    text={'/challenge':'Performing security verification','/deny':'Access Denied','/login':'<input type=password>','/missing':'empty article','/ok':'<main><h1>Success</h1>Electric cars in the local test catalog cost $32,000.</main>'}.get(self.path,'<main>The intermediate page provides enough text for the next decision '+self.path+'</main>')
    if self.path=='/pending':
        text="""Performing security verification<button onclick="document.body.innerHTML='<main><h2>Synthetic heading</h2>Local public content is now ready for reading without navigation.</main>'">Finish</button>"""
    self.send_response(403 if self.path in ('/deny','/challenge') else 200)
    self.send_header('Content-Type','text/html');self.end_headers()
    self.wfile.write(('<html><title>Read</title><body>'+text+'</body></html>').encode())
s=ThreadingHTTPServer(('127.0.0.1',0),H)
threading.Thread(target=s.serve_forever,daemon=True).start()
base='http://127.0.0.1:'+str(s.server_port)
def waitfor(fn,t=7):
 end=time.monotonic()+t
 while time.monotonic()<end and not fn():wait(50)
 assert fn(),(hits,w.gen,r.ticket,w.web.page().isLoading(),r.held,w.web.xy_http,a.log.toPlainText()[-150:])

# 仅在离线回归中将可选来源替换为环回测试服务器。
def local(url):
    if url.startswith((base+'/', base.replace('127.0.0.1','localhost')+'/')):
        return QUrl(url)


def scripted(net,key,task,history,page,done):
    decisions.append((len(history),page))
    item = actions.pop(0)
    QTimer.singleShot(60,lambda:done(item))


def visit(path):
    return dict(action='open', url=base+path, reason='测试下一页')


try:
    a=w.assistant
    a.toggle()
    a.enter()
    wait(600)
    r=w.replan
    v=w.web
    assert not any(map(rp.public_goal,['打开NBA官网','去NBA官网查比分','查我的订单','公开搜索 我的密码','帮我投递简历','只查汽车之家电动车价格','搜索 苹果']))
    assert all(map(rp.public_goal,['查一下昨天的NBA比分','调研光伏材料的应用','查美国电动车价格','搜索 电影节，不限来源']))
    assert not any(map(rp.public_url,['http://foo.org','https://127.0.0.1','https://test.local','https://abc.com/logout','https://some.host:8080/']))
    assert rp.public_url('https://docs.python.org/3/')
    print('intent and URL checks OK',flush=True)
    voice=w.voice.voice
    received=[]
    voice.deliver=lambda cid,result:received.append((cid,result))
    voice.begin('1')
    voice.go(QUrl(base+'/challenge'))
    waitfor(lambda:bool(received))
    assert r.held=='challenge' and received[-1][1]['status']=='waiting_for_user'
    voice.tool('2','browser_inspect','')
    assert received[-1][1]['status']=='blocked'
    v.setUrl(QUrl(base+'/ok'))
    wait(600)
    assert r.held
    r.check.click()
    waitfor(lambda:not r.held)
    print('challenge and user resume OK',flush=True)

    with patch('call_feedback.play_local') as output,patch('call_feedback.verified_pcm') as synth:
        for kind in ('verified','connected','ended','failed'):
            a.play_cue(kind)
        output.assert_not_called()
        synth.assert_not_called()
    from PySide6.QtWidgets import QDialogButtonBox,QApplication
    def preview():
        voice.tool('preview','browser_inspect','')
        waitfor(lambda:voice.dialog is not None)
        assert voice.dialog.objectName()=='webApproval' and not QApplication.activeModalWidget()
        assert voice.dialog.buttons.isHidden()
        voice.dialog.review.click()
        return voice.dialog.findChild(QDialogButtonBox)
    a.auto.setChecked(False)
    a.s.setValue('web_share_language','zh')
    a.tabs.setCurrentIndex(1)
    if not a.side.isHidden():a.toggle()
    voice.tool('hidden','browser_inspect','')
    waitfor(lambda:voice.dialog is not None)
    card=voice.dialog
    assert a.side.isHidden() and a.tabs.currentIndex()==1 and not QApplication.activeModalWidget()
    a.toggle()
    assert a.tabs.currentIndex()==1
    a.tabs.setCurrentWidget(a)
    assert card.area.isHidden() and card.buttons.isHidden()
    card.buttons.button(QDialogButtonBox.Yes).click()
    assert voice.dialog is card and card.isEnabled()
    snapshot=card.area.toPlainText()
    card.language.click()
    assert card.review.text().startswith('Review') and card.area.toPlainText()==snapshot
    card.decline.click()
    assert received[-1][1]['status']=='denied' and not received[-1][1]['page']
    assert preview().button(QDialogButtonBox.Yes).text().startswith('Send once')
    voice.limit=time.monotonic()-1
    voice.review()
    assert received[-1][1]['status']=='expired' and not received[-1][1]['page']
    preview()
    voice.gen-=1
    voice.review()
    assert received[-1][1]['status']=='expired' and not received[-1][1]['page']
    preview().button(QDialogButtonBox.No).click()
    assert received[-1][1]['status']=='denied' and not received[-1][1]['page']
    preview().button(QDialogButtonBox.Yes).click()
    waitfor(lambda:not voice.request)
    assert received[-1][1]['status']=='ok' and received[-1][1]['page']
    buttons=preview()
    js(v,"document.body.innerHTML='<main>Please solve the challenge below to continue</main>'")
    buttons.button(QDialogButtonBox.Yes).click()
    waitfor(lambda:r.held=='challenge')
    assert voice.dialog is None and 'page' not in received[-1][1]
    r.cancel()
    r.reset_page()
    a.auto.setChecked(True)
    voice.tool('auto','browser_inspect','')
    waitfor(lambda:r.held=='challenge')
    assert received[-1][1]['reason']=='challenge' and 'controls' not in received[-1][1]
    assert voice.dialog is None
    r.cancel()
    r.reset_page()
    a.auto.setChecked(False)
    v.setUrl(QUrl(base+'/ok'))
    waitfor(lambda:not v.page().isLoading() and v.url().path()=='/ok')
    wait(350)
    preview()
    js(v,"document.body.innerHTML='<main>Please solve the challenge below to continue</main>'")
    waitfor(lambda:r.held=='challenge' and voice.dialog is None)
    assert not received[-1][1].get('page')
    r.cancel()
    r.reset_page()
    print('inline web approval, dynamic challenge, stale preview, automatic control guard OK',flush=True)
    # Synthetic single-page challenge. No network action or model retry after user completion.
    with patch.object(a,'play_cue') as cue:
        v.setUrl(QUrl(base+'/pending'))
        waitfor(lambda:r.held=='challenge')
        r.review_timer.setInterval(120)
        wait(360)
        assert r.held and not cue.called
        before=hits.count('/pending')
        js(v,"document.querySelector('button').click()")
        waitfor(lambda:not r.held)
        waitfor(lambda:'Synthetic heading' in a.log.toPlainText())
        wait(360)
        cue.assert_called_once_with('ding')
        assert hits.count('/pending')==before
        v.setUrl(QUrl(base+'/pending'))
        waitfor(lambda:r.held=='challenge')
        r.cancel()
        js(v,"document.querySelector('button').click()")
        wait(450)
        assert not r.review_timer.isActive() and cue.call_count==1
        r.reset_page()
        r.review_timer.setInterval(1250)
    print('automatic check, one notification and cancellation OK',flush=True)
    from voice import Voice
    import json
    q=w.voice.q
    old_cloud=voice.cloud
    with patch.object(q,'send') as send,patch.object(a,'play_cue') as cue:
        q.active=True
        q.activity='listening'
        voice.cloud=q
        q.pending='verification-test'
        v.setUrl(QUrl(base+'/pending'))
        waitfor(lambda:r.held=='challenge')
        Voice.deliver(voice,q.pending,dict(status='waiting_for_user',reason='challenge'))
        assert r.notice_call=='verification-test' and not send.called
        r.review_timer.setInterval(120)
        js(v,"document.querySelector('button').click()")
        waitfor(lambda:not r.held)
        wait(350)
        assert [c.args[0] for c in send.call_args_list]==['conversation.item.create','response.create']
        item=send.call_args_list[0].kwargs['item']
        assert item['type']=='function_call_output' and item['call_id']=='verification-test'
        assert json.loads(item['output'])==dict(status='verification_passed',page_readable=True,page_content_shared=False,excerpt_count=1)
        cue.assert_called_once_with('ding')
        assert q.pending is None
        q.active=False
        q.sources.reset()
        voice.cloud=old_cloud
        r.review_timer.setInterval(1250)
    print('one English verification tool result and response, no page content OK',flush=True)
    assert not hasattr(a,'research')
    with patch.object(r,'run_experiment',side_effect=AssertionError('普通对话误触发实验')), \
         patch('planning_model.api_key',side_effect=AssertionError('不应读取实验密钥')):
        before=w.web
        a.run('查一下公开资料')
        a.spoken('user','查一下公开资料')
        voice.navigate('standalone','查一下公开资料')
        assert w.web is before and not r.plan
        assert received[-1][1]['status']=='invalid_target'
        assert 'AI 调研' not in a.log.toPlainText()
    print('general text and voice routing OK',flush=True)
    with patch('planning_model.api_key',return_value='dummy'), patch('planning_model.decide',scripted), \
         patch('replanner.public_url',local), patch('public_queries.public_url',local):
        decisions=[]
        actions=[visit('/p'+str(i)) for i in range(5)] + [visit('/ok'),dict(action='answer',answer='价格为 32000 美元',quote='$32,000')]
        r.run_experiment('调研某个商品的价格')
        waitfor(lambda:not r.plan,12)
        assert len(r.steps)==6 and '价格为 32000 美元' in a.log.toPlainText()
        assert w.web.page().profile().isOffTheRecord()
        print('6 pages, model-driven stop, isolated tab OK',flush=True)

        actions=[visit('/deny'),dict(action='open',url=base.replace('127.0.0.1','localhost')+'/ok'),dict(action='answer',answer='已查证',quote='$32,000')]
        r.run_experiment('查电动车价格')
        waitfor(lambda:not r.plan)
        assert '已查证' in a.log.toPlainText()
        assert not decisions[-2][1] and len(r.steps)==2
        print('experimental cross-source decision without denied page content OK',flush=True)

        actions=[visit('/login')]
        r.run_experiment('调研公开数据')
        waitfor(lambda:not r.plan)
        assert r.held=='login'
        w.web.setUrl(QUrl(base+'/ok'))
        wait(600)
        r.resume()
        waitfor(lambda:not r.held)
        print('login and resume OK',flush=True)

        actions=[visit('/ok'),visit('/ok')]
        r.run_experiment('调研公开数据')
        waitfor(lambda:not r.plan)
        assert len(r.steps)==1 and '已访问' in a.log.toPlainText()
        actions=[visit('/ok'),dict(action='answer',answer='错误结论',quote='不存在的引文')]
        r.run_experiment('调研公开数据')
        waitfor(lambda:not r.plan)
        assert '错误结论' not in a.log.toPlainText()
        print('repeat and unsupported answer rejected OK',flush=True)
        n=hits.count('/ok')
        for mode in ['cancel','switch']:
            actions=[visit('/ok')]
            r.run_experiment('调研公开数据')
            if mode=='switch':w.pages.add(start=False)
            else:r.cancel()
            wait(300)
            assert not r.plan and hits.count('/ok')==n
        print('cancel and tab switch OK',flush=True)
finally:
    s.shutdown()
    w.shutdown()
    w.close()

