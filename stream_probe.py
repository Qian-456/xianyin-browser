"""Qt Realtime protocol probe. No microphone, history, playback or tool effects."""
import os
import time
from PySide6.QtCore import QCoreApplication, QSettings, QTimer
from planning_model import api_key
from qwen_live import Live, MODEL


class Probe(Live):
    def handle_event(self, e):
        t = e['type']
        if t.endswith(('added','arguments.done','item.done','created')): print(list(e),e.get('output_index'),e.get('item',{}).get('status'))
        item = e.get('item', {})
        r = e.get('response', {})
        print(round((time.perf_counter()-self.start)*1000, 2), t,
              item.get('type',''), item.get('name',''),
              bool(e.get('call_id') or item.get('call_id')),
              len(e.get('arguments') or item.get('arguments') or ''), flush=True)
        if t == 'session.updated':
            self.guard.stop()
            self.start = time.perf_counter()
            self.send('conversation.item.create', item=dict(type='message',role='user',
                      content=[dict(type='input_text',text='请调用 local_calc 计算 12345 乘 6789')]))
            self.send('response.create')
        elif t == 'response.done':
            print(r.get('status'),r.get('usage'),flush=True)
            self.close('done')
        elif t in ('session.created','error'):
            super().handle_event(e)


if __name__ == '__main__':
    app = QCoreApplication([])
    settings = QSettings('BrowserAssistantDemo','Voice')
    key = api_key('',settings.value('dashscopeConfig',''))
    direct = settings.value('qwenDirect',False,type=bool)
    print(MODEL, 'configured',bool(key),'direct',direct,flush=True)
    q = Probe()
    q.ended.connect(lambda reason: (print(reason), app.exit(int(reason!='done'))))
    q.start = time.perf_counter()
    q.open(settings.value('workspace',os.getenv('DASHSCOPE_WORKSPACE_ID','')),key,direct=direct)
    QTimer.singleShot(30000,lambda:q.close('timeout'))
    raise SystemExit(app.exec())
