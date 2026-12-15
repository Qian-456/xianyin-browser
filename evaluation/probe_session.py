"""One synthetic session handshake. No audio, real page or credentials in output."""
import json,re
from channel import Channel
from compare_todo import PROMPT
class Probe(Channel):
    def recv(self):
        event=json.loads(self.ws.recv(timeout=22))
        print('event',event.get('type'),sorted(event.keys()))
        if event.get('type')=='error' or 'type' not in event:
            data=event.get('error') or event
            msg=str(data.get('message','')).lower()
            print('code',re.sub('[^a-zA-Z0-9._-]','',str(data.get('code','')))[:55],
                  'flags',[w for w in ('quota','balance','workspace','rate','expired','limit','invalid','free','arrear','permission','billing','欠费','限流','额度') if w in msg])
            raise SystemExit(1)
        return event
if __name__=='__main__':
    x=Probe('qwen')
    try:x.setup(PROMPT)
    finally:x.close()
