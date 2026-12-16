"""One opt-in, text-only Realtime request for the fixed Chinese verification cue."""
import argparse
import base64
import json
import os
import re
from pathlib import Path
import tempfile
import time
import wave

from call_feedback import verified_path, VERIFIED_TEXT, read_clip


def generate(key):
    from websockets.sync.client import connect
    from qwen_live import MODEL, endpoint, base_session
    config = dict(modalities=['text','audio'], audio=base_session()['audio'],
                  instructions='你为语音助手录制一条简短提示。只用自然、清晰、亲切的普通话原样念出用户引号里的句子。不要加任何前后缀。',
                  max_response_output_tokens=320,turn_detection=None)
    if config['audio']['output']['voice']!='Tina':
        raise ValueError('unexpected voice')
    with connect(endpoint(os.environ.get('DASHSCOPE_WORKSPACE_ID','')),open_timeout=12,close_timeout=3,
                 additional_headers={'Authorization':'Bearer '+key}) as ws:
        def send(kind,**data):
            ws.send(json.dumps(dict(type=kind,**data)))
        pcm=bytearray()
        transcript=''
        deadline=time.monotonic()+30
        requested=False
        while time.monotonic()<deadline:
            event=json.loads(ws.recv(timeout=12))
            t=event['type']
            if t=='error':
                raise RuntimeError(str(event['error'].get('code','service error'))[:60])
            if t=='session.created':
                send('session.update',session=config)
            elif t=='session.updated' and not requested:
                requested=True
                send('conversation.item.create',item=dict(type='message',role='user',
                     content=[dict(type='input_text',text='请只朗读引号中的提示语，不要回答问题：“'+VERIFIED_TEXT+'”')]))
                send('response.create')
            elif t=='response.audio.delta':
                pcm.extend(base64.b64decode(event['delta'],validate=True))
                if len(pcm)>240000:
                    raise ValueError('audio too long')
            elif t=='response.audio_transcript.delta':
                transcript+=event['delta']
            elif t=='response.audio_transcript.done':
                transcript=event.get('transcript') or transcript
            elif t=='response.done':
                result=event['response']
                if not transcript:
                    transcript=''.join(part.get('transcript','') for item in result.get('output',[])
                                       for part in item.get('content',[]))
                print('status',result.get('status'),'samples',len(pcm)//2)
                normalize=lambda text: re.sub(r'[\W_]+','',text)
                if result.get('status')!='completed' or normalize(transcript)!=normalize(VERIFIED_TEXT):
                    raise ValueError('unexpected transcript or incomplete response')
                usage=result.get('usage') or {}
                print(MODEL,'Tina',transcript,'tokens',usage.get('total_tokens'))
                return bytes(pcm)
    raise TimeoutError('response timeout')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--generate',action='store_true',required=True,help='one billable request')
    parser.add_argument('--replace',action='store_true',help='replace an existing local cue')
    args=parser.parse_args()
    path=verified_path()
    if path.exists() and not args.replace:
        parser.error('cue already cached')
    key=os.environ.pop('DASHSCOPE_API_KEY','')
    if not key:
        parser.error('DASHSCOPE_API_KEY required')
    path.parent.mkdir(parents=True,exist_ok=True)
    pcm=generate(key)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        candidate=Path(tmp)/path.name
        with wave.open(str(candidate),'wb') as out:
            out.setparams((1,2,24000,0,'NONE','not compressed'))
            out.writeframes(pcm)
        if read_clip(candidate)!=pcm:
            raise ValueError('cue verification failed')
        if args.replace:
            candidate.replace(path)
        else:
            os.link(candidate,path)
    print('cached',round(len(pcm)/48000,3),'s')


if __name__=='__main__':
    main()
