import json,os
from pathlib import Path
from websockets.sync.client import connect
from threading import Event
import re
service_blocked=Event()
class ProviderError(RuntimeError):
    pass

def checked_event(e):
    if e.get('type')!='error' and e.get('type'):return e
    err=e.get('error') or e
    code=err.get('code') if isinstance(err,dict) else None
    code=code if isinstance(code,str) and re.fullmatch(r'[a-zA-Z0-9_.-]{1,64}',code) else 'UnexpectedEvent'
    if code in ('Arrearage','InvalidApiKey','AccessDenied','InsufficientBalance'):
        service_blocked.set()
    raise ProviderError(code)
BASE=Path(__file__).resolve().parent
class Channel:
    def __init__(self,provider):
        if service_blocked.is_set():raise ProviderError('ServiceStopped')
        self.q=provider=='qwen'
        if not self.q:raise ValueError("Qwen only")
        key=os.environ['DASHSCOPE_API_KEY']
        self.ws=connect('wss://dashscope.aliyuncs.com/api-ws/v1/realtime?model=qwen3.8-omni-flash-realtime',proxy=None,additional_headers={'Authorization':'Bearer '+key},open_timeout=12,close_timeout=.3)
        self.model=self.until('session.created')['session']['model']
    def send(self,t,**kw):
        data=dict(type=t,**kw)
        self.ws.send(json.dumps(data))
    def recv(self):
        e=json.loads(self.ws.recv(timeout=22))
        return checked_event(e)
    def until(self,t):
        for _ in range(1200):
            e=self.recv()
            if e['type']==t:return e
        raise TimeoutError
    def setup(self,prompt):
        if self.q:s=dict(modalities=['text'],turn_detection=None,instructions=prompt)
        else:s=dict(type='realtime',output_modalities=['text'],audio=dict(input=dict(turn_detection=None,transcription=None)),instructions=prompt,max_output_tokens=700,tools=[])
        specs=[
          ('search','Look up public web information',{'search':'short search query'}),
          ('open_link','Follow a numbered link from the latest observation',{'link':'number as string'}),
          ('fill_form','Set all fields in the dedicated test form, then submit once',{'values':'JSON string of field index to value. Example {"0":"Alice","1":"yes","2":"file"}'}),
          ('finish','Return the final answer or state the blocker',{'answer':'concise reply'})]
        s['tools']=[]
        for n,d,fields in specs:
            f=dict(name=n,description=d,parameters=dict(type='object',properties={k:dict(type='string',description=v) for k,v in fields.items()},required=list(fields),additionalProperties=False))
            s['tools'].append(dict(type='function',function=f) if self.q else dict(type='function',**f))
        if not self.q:s['tool_choice']='required'
        self.send('session.update',session=s)
        self.until('session.updated')
    def close(self):self.ws.close()
