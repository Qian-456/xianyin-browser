"""Explicit paid Gmail latency experiment. No send operation or mailbox inspection."""
import argparse
import json
import os
import time
import wave
from array import array
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PySide6.QtCore import QTimer, Qt, QUrl
from PySide6.QtWidgets import QPlainTextEdit
import qwen_live as live
from web_actions import target

clock = time.perf_counter
GMAIL = 'https://mail.google.com/'



def endpoint_ms(data):
    # Last active 10 ms frame. Ignore isolated clicks in the tail.
    samples = array('h', data)
    energy = [(sum(x*x for x in samples[i:i+160])/160)**0.5
              for i in range(0,len(samples),160)]
    floor = sorted(energy)[len(energy)//10]
    threshold = max(75, floor*3, max(energy)*0.025)
    active = [v>threshold for v in energy]
    end = max(i+1 for i,a in enumerate(active) if a and sum(active[max(0,i-4):i+1])>=3)
    return end*10


def fixture(path):
    with wave.open(str(path),'rb') as f:
        assert f.getparams()[:3]==(1,2,16000)
        raw = f.readframes(f.getnframes())
    return bytes(12800)+raw+bytes(96000)


class Trial:
    def __init__(self,case,data,vad):
        self.case = case
        self.data = data
        self.vad = vad
        self.row = dict(case=case,vad=vad,start=datetime.now().isoformat(),
                        events=[],writes=0)
        if data is not None:
            self.row['tail'] = endpoint_ms(data)
        self.q = w.voice.q
        self.original_event = self.q.handle_event
        self.original_dispatch = self.q.dispatch
        self.row['usage'] = []
        self.row['model'] = live.MODEL
        self.original_url = w.web.setUrl
        self.pump = QTimer()
        self.pump.setTimerType(Qt.PreciseTimer)
        self.pump.timeout.connect(self.feed)
        self.pos = 0
        self.origin = None
        self.complete = False
        self.busy = False

    def mark(self,k):
        if self.origin is not None:
            self.row.setdefault(k,round((clock()-self.origin)*1000,2))

    def start(self,audio):
        self.audio = audio
        audio.reader = SimpleNamespace(readAll=lambda:self.chunk)
        audio.mic = SimpleNamespace(stop=self.pump.stop)
        self.origin = clock()
        self.pump.start(40)

    def feed(self):
        self.chunk = self.data[self.pos:self.pos+1280]
        self.pos += len(self.chunk)
        if not self.chunk:
            return self.pump.stop()
        if self.pos//32 >= self.row['tail'] and 'end' not in self.row:
            self.mark('sent')
            self.row['end'] = self.row['sent']-(self.pos//32-self.row['tail'])
        self.audio.record()
        if not self.vad and self.pos//32 >= self.row['tail']+80:
            self.pump.stop()
            self.mark('release')
            self.q.send('input_audio_buffer.commit')
            self.q.send('response.create')


    def config(self):
        cfg = original_session()
        cfg['turn_detection']['silence_duration_ms'] = self.vad
        if not self.vad:
            cfg['turn_detection'] = None
        if self.case!='stock':
            cfg['instructions'] += ('用户说邮箱默认指 Gmail。要求打开邮箱并写邮件时，'
                '先只用 browser_open 打开 Gmail，target 写 Gmail。收到 opening 后立即调用 '
                'draft_preview 在本地拟写完整邮件，联系人可以是称呼，绝不编造地址或签名，不发送。')
            cfg['tools'].append(dict(type='function',function=dict(name='draft_preview',
                description='仅在本地展示未发送的邮件，收件人称呼留待用户确认。',
                parameters=dict(type='object',properties={k:dict(type='string')
                    for k in ('recipient','subject','body')},required=['recipient','subject','body'],
                    additionalProperties=False))))
        return cfg

    def event(self,e):
        t = e['type']
        if t=='session.updated':
            self.row['server_vad'] = (e.get('session',{}).get('turn_detection') or {}).get('silence_duration_ms')
        if t=='error':
            self.row['error'] = e.get('error',{}).get('code')
        if t in ('input_audio_buffer.speech_started','input_audio_buffer.speech_stopped',
                 'input_audio_buffer.committed','response.created','response.output_item.added',
                 'response.function_call_arguments.delta','response.function_call_arguments.done',
                 'response.output_item.done','response.done'):
            self.mark(t)
            self.row['events'].append(t)
            if len(self.row['usage'])==1:
                self.mark('second_'+t)
        if t=='response.done':
            self.row['usage'].append(e['response'].get('usage'))
            if not any(i.get('type')=='function_call' for i in e['response'].get('output',[])):
                self.finish('no_call')
        if t=='input_audio_buffer.speech_stopped' and 'end' not in self.row:
            self.row['split'] = True
        if t=='input_audio_buffer.speech_started' and self.row.get('split'):
            self.row['second_start'] = True
        if t=='conversation.item.input_audio_transcription.completed':
            return
        self.original_event(e)

    def dispatch(self,item):
        if self.row.get('split'):
            return self.finish('split')
        self.mark('dispatch')
        name = item.get('name')
        try:
            args = json.loads(item['arguments'])
            if not isinstance(args,dict):
                raise ValueError
        except (KeyError,ValueError,TypeError):
            return self.finish('invalid')
        if self.busy and name=='draft_preview' and self.case!='stock':
            if set(args)!={'recipient','subject','body'} or not all(
                    isinstance(v,str) and 0<len(v.strip())<=1200 for v in args.values()):
                return self.finish('invalid_draft')
            body = args['body']
            self.row['matches'] = ['老板' in args['recipient'], '顺利' in body,
                                   '明天' in body and '报告' in body]
            text = '待确认，未发送\n'+'\n'.join(args[k] for k in ('recipient','subject','body'))
            preview.setPlainText(text)
            self.mark('draft')
            return self.finish('ok' if preview.toPlainText()==text and all(self.row['matches']) else 'check')
        if self.busy or name!='browser_open' or not isinstance(args.get('target'),str):
            return self.finish('unexpected')
        value = args['target']
        url = target(value,None)
        if self.case!='stock' and value.strip().lower() in ('gmail','邮箱','谷歌邮箱'):
            item = dict(item,arguments=json.dumps(dict(target=GMAIL)))
            url = QUrl(GMAIL)
        if not url or url.host()!='mail.google.com' or url.path() not in ('','/','/mail/','/mail/u/0/') or url.hasQuery() or url.hasFragment() or url.port()!=-1:
            return self.finish('no_gmail_route')
        self.busy = True
        self.original_dispatch(item)

    def url(self,u):
        self.mark('action')
        self.row['writes'] += 1
        self.original_url(u)
        self.mark('returned')
        # Acknowledge initiation only. Do not read the inbox or claim login.
        cid = self.q.pending
        w.voice.voice.clear()
        if self.case!='stock':
            self.mark('followup')
            self.q.answer(cid,dict(status='opening'))

    def loaded(self,ok):
        if self.busy:
            self.mark('loaded')
            host = w.web.url().host()
            self.row['page'] = ('login' if host=='accounts.google.com' else
                'gmail_host' if host=='mail.google.com' else 'other') if ok else 'failed'
            if self.case=='stock':
                self.finish('navigation_only')

    def finish(self,status):
        if not self.complete:
            self.mark('finish')
            self.row['status'] = status
            self.complete = True

    def run(self):
        q = self.q
        preview.clear()
        w.web.setHtml('<html><body>Ready</body></html>')
        wait(220)
        with (patch.object(live,'session',self.config),
              patch.object(live.Audio,'start',lambda a:self.start(a)),
              patch.object(q,'handle_event',self.event),
              patch.object(q,'dispatch',self.dispatch),
              patch.object(w.web,'setUrl',self.url)):
            w.web.loadFinished.connect(self.loaded)
            q.open(w.voice.workspace,w.voice.key,direct=w.voice.direct_voice())
            deadline = clock()+25
            while q.ws and clock()<deadline and (not self.complete or (self.row.get('split') and 'end' not in self.row)):
                wait(10)
            self.finish('timeout' if q.ws else 'closed')
            self.pump.stop()
            q.close()
            until = clock()+3
            while self.busy and 'loaded' not in self.row and clock()<until:
                wait(20)
            w.web.loadFinished.disconnect(self.loaded)
        if self.row.get('split'):
            self.row['status'] = 'split'
        self.row['stop'] = datetime.now().isoformat()
        with args.log.open('a',encoding='utf8') as log:
            print(json.dumps(self.row),file=log)
        wait(60)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--paid',action='store_true',required=True)
    parser.add_argument('path',type=Path)
    parser.add_argument('--log',type=Path,required=True)
    parser.add_argument('--n',type=int,default=1,choices=range(1,11))
    parser.add_argument('--arms',nargs='+',default=['320','520','0'])
    args = parser.parse_args()
    if args.log.exists() or args.log.suffix!='.log':
        parser.error('choose a fresh .log path')
    os.environ['XY_TEST_PROFILE']='XYVoiceTiming'
    os.environ['XIANYIN_STREAM_TOOLS']='0'
    # Use the desktop's existing network settings.
    from live_web import w,wait
    preview = QPlainTextEdit()
    original_session = live.session
    try:
        w.assistant.remember.setChecked(False)
        wait(600)
        assert w.voice.isq() and w.voice.key and not w.voice.q.stream
        audio = fixture(args.path)
        for i in range(args.n):
            for arm in (args.arms[::-1] if i%2 else args.arms):
                Trial(arm,audio,320 if arm=='stock' else int(arm)).run()
    finally:
        w.shutdown()
        w.close()
