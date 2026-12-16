"""Exercise the call indicator without opening a microphone or socket."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from call_panel import Calls


class CallStatusTest(TestCase):
    def test_state_sequence(self):
        panel = Mock()
        panel.isq.return_value = True
        panel.last_end = ''
        panel.q = SimpleNamespace(ws=None, active=False, muted=False)
        panel.info.text.return_value = 'listening'
        self.assertIn('未连接', Calls.call_status(panel))
        panel.q.ws = object()
        self.assertIn('正在连接', Calls.call_status(panel))
        panel.q.active = True
        self.assertIn('已接通', Calls.call_status(panel))
        panel.q.muted = True
        self.assertIn('静音', Calls.call_status(panel))
        panel.q.active = False
        panel.q.ws = None
        Calls.ended(panel, 'timeout')
        panel.info.text.return_value = 'other'
        self.assertIn('timeout', Calls.call_status(panel))
        self.assertIn('timeout', Calls.call_status(panel))
