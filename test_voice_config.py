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
    toggle = Calls.toggle

    def __init__(self, config):
        self._session_key = ''
        self.settings = Mock()
        self.settings.value.return_value = str(config)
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
        p.q.open.assert_called_once_with('', 'fixture-first')
        self.config.write_text('DASHSCOPE_API_KEY=fixture-next', 'utf8')
        p.toggle()
        self.assertEqual(p.q.open.call_args.args[1], 'fixture-next')
        self.assertEqual(api_key(Panel(self.config).key), 'fixture-next')
        p.settings.setValue.assert_not_called()
        p.configure.assert_not_called()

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
