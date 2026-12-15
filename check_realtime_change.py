"""Offline, injected Realtime events. Real Qt signal and router, stub WPS document."""
import os
import json
from threading import Event
from time import perf_counter
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

os.environ['XY_TEST_PROFILE']='XYCorrectionLocal'
from live_web import w, wait


def measure(stage, short):
    a = w.assistant
    service = a.desktop
    q = a.v.q
    entered, release = Event(), Event()
    written = []
    class Stub:
        def run(self, plan, folder, stop):
            if plan.text=='初稿':
                if stage=='during':
                    written.append(plan.text)
                entered.set()
                release.wait(4)
                if stage!='during' and not stop():
                    written.append(plan.text)
            else:
                written.append(plan.text)
            return '模拟完成'
        def release(self):
            pass

    def speech(index):
        q.handle_event({'type':'input_audio_buffer.speech_started','item_id':str(index)})
    def transcript(index,text):
        q.handle_event({'type':'conversation.item.input_audio_transcription.completed',
                        'item_id':str(index),'transcript':text})
    def idle():
        for _ in range(200):
            wait(10)
            if not service.busy:
                return
        raise RuntimeError('timeout')

    with TemporaryDirectory() as tmp, patch.object(service,'writer',Stub()), \
            patch.object(service,'confirm',return_value=True), patch.object(a,'note'), \
            patch.object(service,'cost_file',Path(tmp)/'cost.jsonl'):
        q.active = True
        try:
            speech(1)
            transcript(1,'打开WPS写上“初稿”')
            assert entered.wait(2)
            if stage=='after':
                release.set()
                idle()
            t = perf_counter()
            speech(2)
            elapsed = round((perf_counter()-t)*1000,2)
            cancelled = service.stop.is_set()
            if stage=='before':
                release.set()
                idle()
            transcript(2,'不对，改成“终稿”' if short else '打开WPS写上“终稿”')
            release.set()
            idle()
            return dict(stage=stage,short=short,stop_flag=cancelled,event_ms=elapsed,
                        first_written='初稿' in written,new_written='终稿' in written,
                        only_corrected=written==['终稿'])
        finally:
            release.set()
            q.active=False


if __name__=='__main__':
    try:
        wait(500)
        for timing in ('before','during','after'):
            for abbreviated in (True,False):
                print(json.dumps(measure(timing,abbreviated)),flush=True)
    finally:
        w.shutdown()
