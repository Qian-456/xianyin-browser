"""Opt-in synthetic speech only. No microphone, existing profile, or arbitrary tool dispatch."""
import argparse
import re
import base64
import json
import os
from pathlib import Path
import tempfile
import time
import wave

from qwen_live import session, endpoint
from websockets.sync.client import connect


def speech(root, text):
    from win32com.client import Dispatch
    path = root/'speech.wav'
    voice, stream = Dispatch('SAPI.SpVoice'),Dispatch('SAPI.SpFileStream')
    voice.Rate = 3
    voice.Voice = next(token for token in voice.GetVoices() if 'Huihui' in token.GetDescription())
    stream.Format.Type = 18
    stream.Open(str(path),3,False)
    try:
        voice.AudioOutputStream = stream
        voice.Speak(text)
    finally:
        stream.Close()
    with wave.open(str(path)) as audio:
        assert (audio.getframerate(),audio.getsampwidth(),audio.getnchannels())==(16000,2,1)
        pcm = audio.readframes(audio.getnframes())
        assert 8000<len(pcm)<320000
        return pcm


def trial(mode, turns):
    conf = session()
    conf['max_response_output_tokens'] = 128
    if mode=='proposal':
        conf.update(modalities=['text'],tools=[],
            instructions='你是表格编辑助手，只记录当前用户要求。固定测试表格仅有一个数字目标。'
                         '用户可随时更正之前的数字。每轮只输出用户最新指定的阿拉伯数字，不要解释。')
    from contextlib import ExitStack
    stack = ExitStack()
    ws = stack.enter_context(connect(endpoint(''),proxy=None,open_timeout=12,close_timeout=.4,
                 additional_headers={'Authorization':'Bearer '+os.environ['DASHSCOPE_API_KEY']}))
    def send(kind,**data):
        ws.send(json.dumps(dict(type=kind,**data)))
    def receive(timeout):
        e = json.loads(ws.recv(timeout=timeout))
        if e['type']=='error':
            raise RuntimeError(e['error'].get('code','provider_error'))
        return e
    try:
        first = receive(10)
        assert first['type']=='session.created'
        send('session.update',session=conf)
        while receive(10)['type']!='session.updated':
            pass
        started = time.perf_counter()
        log, responses = [], []
        total_pcm = 0
        def ms():
            return round(1000*(time.perf_counter()-started))
        def event(e):
            t = e['type']
            if t in ('input_audio_buffer.speech_started','input_audio_buffer.speech_stopped',
                     'response.created','conversation.item.input_audio_transcription.completed'):
                log.append((ms(),t,e.get('transcript','')[:80]))
            if t=='response.done':
                r = e['response']
                output = r.get('output',[])
                value = ''.join(c.get('text') or c.get('transcript','')
                                for item in output for c in item.get('content',[]))
                responses.append(dict(ms=ms(),status=r['status'],reply=value[:160],
                                 tools=[(i['name'],i.get('arguments','')[:110]) for i in output if i.get('name')],usage=r.get('usage')))
        for i,pcm in enumerate(turns):
            log.append((ms(),'send',i))
            raw = pcm + bytes(16000 if i==0 else 32000)
            for pos in range(0,len(raw),3200):
                chunk = raw[pos:pos+3200]
                send('input_audio_buffer.append',audio=base64.b64encode(chunk).decode())
                total_pcm += len(chunk)
                until = started+total_pcm/32000
                while time.perf_counter()<until:
                    try:
                        event(receive(max(.001,until-time.perf_counter())))
                    except TimeoutError:
                        break
                    if len(responses)>=4:
                        print(json.dumps(dict(mode=mode,events=log,answers=responses),ensure_ascii=False))
                        return responses
        deadline = time.perf_counter()+8
        while time.perf_counter()<deadline and len(responses)<4:
            try:
                event(receive(1))
            except TimeoutError:
                if len(responses)>=2 and responses[-1]['status']=='completed':
                    break
        print(json.dumps(dict(mode=mode,events=log,answers=responses),ensure_ascii=False),flush=True)
        return responses
    finally:
        stack.close()


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--live',choices=['stock','proposal'],required=True)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        turns = [speech(root,t) for t in ('把表格里第二行第二列的数字改成十二。','不对，改成三十五。')]
        print('PCM seconds', [len(x)/32000 for x in turns], flush=True)
        try:
            result = trial(args.live,turns)
        except Exception as exc:
            print(type(exc).__name__, str(exc)[:65] if type(exc) is RuntimeError else 'connection or protocol error')
            raise SystemExit(1)
        os.environ.pop('DASHSCOPE_API_KEY',None)
        if (args.live=='proposal' and 2<=len(result)<=4 and result[-1]['status']=='completed'
                and re.fullmatch(r'[0-9]{1,3}',result[-1]['reply'].strip())):
            from trial_native import fixture, run_case
            from desktop.office_native import sheet_data
            fixture(root)
            row = run_case(root,'wps','sheet','write',dict(range='B2',values=json.dumps([[int(result[-1]['reply'])]])))
            assert row['ok'] and sheet_data(root/'wps-write.xlsx',dict(sheet=1))[1][2,2][0]==35
            print('validated final WPS copy B2=35',row['ms'])
