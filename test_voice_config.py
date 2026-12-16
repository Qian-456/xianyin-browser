"""Offline tests. No user settings, network, audio or real credentials."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from call_panel import Calls
from planning_model import api_key


class Panel:
    key = Calls.key
    direct_voice = Calls.direct_voice
    toggle = Calls.toggle

    def __init__(self, config):
        self._session_key = ''
        self.settings = Mock()
        self.settings.value.side_effect = lambda k, default, **kw: str(config) if k=='dashscopeConfig' else default
        self.q = SimpleNamespace(ws=None, open=Mock())
        self.workspace = ''
        self.sync = Mock()
        self.isq = lambda: True
        self.configure = Mock()


class ConfigTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, DASHSCOPE_API_KEY='')
        env.start()
        self.addCleanup(env.stop)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name)/'.env'
        self.config.write_text("DASHSCOPE_API_KEY = 'fixture-first'\n", 'utf-8-sig')

    def test_rotate_and_restart(self):
        p = Panel(self.config)
        p.toggle()
        p.q.open.assert_called_once_with('', 'fixture-first', direct=False)
        self.config.write_text('DASHSCOPE_API_KEY=fixture-next', 'utf8')
        p.toggle()
        self.assertEqual(p.q.open.call_args.args[1], 'fixture-next')
        self.assertEqual(api_key(Panel(self.config).key), 'fixture-next')
        p.settings.setValue.assert_not_called()
        p.configure.assert_not_called()

    def test_direct_voice(self):
        from qwen_live import Live
        from PySide6.QtNetwork import QNetworkProxy
        p = Panel(self.config)
        p.settings.value.side_effect = lambda k, *a, **kw: True if k=='qwenDirect' else str(self.config)
        p.toggle()
        p.q.open.assert_called_once_with('', 'fixture-first', direct=True)
        for direct in (True, False):
            with patch('qwen_live.QWebSocket') as factory:
                live = Live()
                with patch.object(live, 'guard'):
                    live.open('', 'fixture-first', direct=direct)
                    setter = factory.return_value.setProxy
                    if direct:
                        self.assertEqual(setter.call_args.args[0].type(), QNetworkProxy.NoProxy)
                    else:
                        setter.assert_not_called()
                    live.close()

    def test_priority(self):
        os.environ['DASHSCOPE_API_KEY'] = 'fixture-env'
        p = Panel(self.config)
        self.assertEqual(p.key, 'fixture-env')
        p._session_key = 'fixture-manual'
        self.assertEqual(p.key, 'fixture-manual')

    def test_unavailable(self):
        for raw in (None, b'OTHER=fixture', b'\xff', b'DASHSCOPE_API_KEY=""'):
            if raw is None:
                self.config.unlink()
            else:
                self.config.write_bytes(raw)
            p = Panel(self.config)
            p.toggle()
            p.configure.assert_called_once()
            p.q.open.assert_not_called()
