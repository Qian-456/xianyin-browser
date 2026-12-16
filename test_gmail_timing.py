"""Synthetic, no browser, account or network."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
import bench_gmail_voice as bench
from report_voice_timing import summary


class TrialTests(unittest.TestCase):
    def setUp(self):
        ui = SimpleNamespace(voice=SimpleNamespace(q=Mock()),web=Mock())
        self.ctx = patch.object(bench,'w',ui,create=True)
        self.ctx.start()
        self.addCleanup(self.ctx.stop)
        self.t = bench.Trial('520',None,520)

    def open(self,value):
        self.t.dispatch(dict(type='function_call',name='browser_open',
                             arguments=json.dumps(dict(target=value))))

    def test_alias(self):
        self.open('邮箱')
        call = self.t.q.dispatch.call_args.args[0]
        self.assertEqual(json.loads(call['arguments']),dict(target=bench.GMAIL))

    def test_no_external_destination(self):
        self.open('https://mail.google.com.example.com')
        self.t.q.dispatch.assert_not_called()

    def test_no_query_or_send(self):
        self.open('https://mail.google.com/?to=test')
        self.t.q.dispatch.assert_not_called()
        self.t.dispatch(dict(name='send_email',arguments='{}'))
        self.t.q.dispatch.assert_not_called()

    def test_split(self):
        self.t.event(dict(type='input_audio_buffer.speech_stopped'))
        self.open('Gmail')
        self.assertEqual(self.t.row['status'],'split')
        self.t.q.dispatch.assert_not_called()

    def test_tail(self):
        audio = bytes(3200)+b'\x00\x10'*1600+bytes(3200)+b'\x00\x10'*40
        self.assertEqual(bench.endpoint_ms(audio),200)

    def test_draft(self):
        self.open('gmail')
        values = dict(recipient='老板',subject='进度',body='进展顺利，明天提交报告。')
        with patch.object(bench,'preview',create=True) as preview:
            preview.toPlainText.side_effect=lambda:preview.setPlainText.call_args.args[0]
            self.t.dispatch(dict(name='draft_preview',arguments=json.dumps(values)))
            self.assertEqual(self.t.row['status'],'ok')

    def test_no_split_latency(self):
        a = dict(case='320',vad=320,usage=[],writes=0,split=True,status='split',end=10,action=1)
        self.assertEqual(summary([a])['ms'],{})


if __name__=='__main__':
    unittest.main()
