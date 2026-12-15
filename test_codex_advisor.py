"""Offline integration of the voice handoff, local CLI and Codex process boundary."""
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import Mock, patch
from PySide6.QtCore import QCoreApplication, QUrl
from qwen_live import Live, session
from voice import Voice
from xy import request
from codex_advisor import advise


class Handoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.q = q = Live()
        q.active = True
        q.send = Mock()
        self.v = v = Voice(q, Mock(), Mock())
        v.w = Mock(gen=1, busy=False)
        v.w.timer.isActive.return_value = False
        v.w.web.url.return_value = QUrl('https://example.org')
        v.w.replan.held = v.w.replan.plan = v.w.assistant.desktop.busy = False
        v.cloud = q
        v.confirm = Mock()
        q.tool.connect(v.tool)
        q.interrupted.connect(v.clear)
        self.addCleanup(v.clear)

    def call(self, cid='one', name='codex_advice'):
        with patch('navigation.inspect', side_effect=lambda w, cb: cb('控件')):
            self.q.handle_event(dict(type='response.done', response=dict(output=[
                dict(type='function_call', name=name, call_id=cid, arguments={'target':'test'})])))

    def test_fast(self):
        self.call(name='local_calc')
        self.v.confirm.assert_not_called()
        self.assertIsNone(self.q.pending)

    @patch('codex_advisor.advise', return_value=dict(status='advice', advice='提示', executed=False))
    def test_return(self, adapter):
        self.call()
        adapter.assert_not_called()
        self.v.confirm.call_args.args[-1]()
        self.v.advisor_result.result(2)
        self.v.review()
        adapter.assert_called_once()
        self.assertIsNone(self.q.pending)
        self.assertIn('advice', str(self.q.send.call_args_list))
        self.q.send.assert_called_with('response.create')
        self.call('second')
        self.v.confirm.assert_called_once()

    @patch('codex_advisor.advise')
    def test_cancel(self, adapter):
        self.call()
        self.q.cut()
        self.v.confirm.call_args.args[-1]()
        adapter.assert_not_called()

    @patch('codex_advisor.advise', return_value=dict(status='advice', advice='stale'))
    def test_stale(self, adapter):
        self.call()
        self.v.confirm.call_args.args[-1]()
        self.v.advisor_result.result(2)
        self.v.w.gen += 1
        self.v.review()
        self.assertNotIn('stale', str(self.q.send.call_args_list))
        self.assertIsNone(self.q.pending)

    @patch('codex_advisor.executable', return_value=None)
    def test_missing(self, exe):
        self.assertNotIn('codex_advice', str(session()['tools']))
        self.assertEqual(request(['assistant','codex','ask','--text','x'])['status'],'blocked')

    @patch('codex_advisor.executable', return_value='codex.exe')
    @patch('codex_advisor.subprocess.Popen')
    def test_cli(self, popen, exe):
        def process(args, **kw):
            self.assertNotIn('synthetic question', args)
            self.assertNotIn('DASHSCOPE_API_KEY', kw['env'])
            self.assertIn('read-only', args)
            Path(args[-2]).write_text('test answer', encoding='utf8')
            p = Mock(returncode=0)
            p.poll.return_value = 0
            return unittest.mock.MagicMock(**{'__enter__.return_value':p})
        popen.side_effect = process
        result=request(['assistant','codex','ask','--text','synthetic question'])
        self.assertEqual(result, dict(status='advice', advice='test answer', executed=False))
        flag=Event()
        flag.set()
        self.assertEqual(advise('x',cancel=flag)['status'],'cancelled')
        popen.assert_called_once()
