"""Paid smoke test for the standalone voice route. Only synthetic or approved PCM."""
import base64
import json
import sys
import time
import wave
from unittest.mock import patch
import xy_chrome


def feed(send,pump):
    with wave.open(sys.argv[1],'rb') as f:
        assert f.getparams()[:3]==(1,2,16000)
        due = time.monotonic()
        while data:=f.readframes(640):
            due += .04
            while time.monotonic()<due:
                pump()
            send('input_audio_buffer.append',audio=base64.b64encode(data).decode())
    return True


if __name__=='__main__' and sys.argv[2:]==['--paid']:
    with patch('xy_chrome.launch',return_value=dict(status='requested')) as launch:
        status,t = xy_chrome.run_turn(feed)
        print(json.dumps(dict(status=status,actions=launch.call_count,
              ms=t.action_ms,usage=t.usage,verified=bool(t.draft and '老板' in t.draft['recipient']
              and all(k in t.draft['body'] for k in ('顺利','明天','报告'))),
              webengine=any('WebEngine' in k for k in sys.modules))))
