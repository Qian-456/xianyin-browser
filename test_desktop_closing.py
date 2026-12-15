"""Run on Windows. Test doubles only, never enumerate or touch the user's apps."""
from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock

from desktop.features import APPS, Request, parse
from desktop import closing, costs
from desktop.service import Service


class CloseTests(unittest.TestCase):
    def setUp(self):
        self.t = closing.Window(41, 200, 'private title', 'Editor')

    def test_explicit_only(self):
        for app, names in APPS.items():
            if names:
                self.assertEqual(parse('关闭 '+app), Request(app,'关闭'))
        for msg in ['请帮我关闭 WPS。','把wps的窗口关掉','退出 WPS','桌面 关掉WPS窗口']:
            self.assertEqual(parse(msg),Request('WPS','关闭'))
        for msg in ['不要关闭WPS','关闭WPS？','关闭WPS吗','关掉它','关闭','换个任务','测试结束',
                    '打开 WPS 然后关闭','关闭全部','关闭网址导航','他说关闭WPS','关闭WPS并保存','关掉当前窗口']:
            self.assertNotEqual(getattr(parse(msg,'WPS'),'action',None),'关闭',msg)

    def test_no_implicit_close_or_launch(self):
        with patch('desktop.closing.request') as send, patch('desktop.feature_run.prepare') as launch:
            with patch('desktop.closing.candidates',return_value=[]):
                service = Service(None)
                try:
                    service.say = Mock()
                    service.feature(service.route('关闭WPS'),False)
                    service.route('切到微信')
                    service.route('测试结束')
                finally:
                    service.shutdown()
            send.assert_not_called()
            launch.assert_not_called()

    def test_picker_and_confirmation(self):
        d = Mock(busy=False,closed=False)
        other = closing.Window(50,201,'other','Writer')
        with patch('desktop.closing.candidates',return_value=[self.t,other]), \
                patch('PySide6.QtWidgets.QInputDialog.getItem') as pick, \
                patch('desktop.closing.request') as send:
            pick.return_value = ('',False)
            Service.close_app(d,'WPS')
            d.submit.assert_not_called()
            pick.return_value = ('2  other',True)
            d.confirm.return_value = False
            Service.close_app(d,'WPS')
            d.submit.assert_not_called()
            d.confirm.return_value = True
            Service.close_app(d,'WPS')
            d.submit.assert_called_once()
            stop = lambda:False
            d.submit.call_args.args[0](stop)
            send.assert_called_once_with('WPS',other,stop)

    def test_recheck_cancel_prompt_hidden_and_destroyed(self):
        for mode,expected in [('stale','blocked'),('cancel','cancelled'),('disabled','blocked'),
                              ('fail','failed'),('prompt','requested'),('hidden','requested'),
                              ('slow','requested'),('gone','verified')]:
            with self.subTest(mode=mode),TemporaryDirectory() as folder,ExitStack() as stack:
                op = costs.Operation(Path(folder)/'log','WPS','关闭')
                stack.enter_context(op.bind())
                user = stack.enter_context(patch('desktop.closing.native.u'))
                stack.enter_context(patch('desktop.closing.native.pid',return_value=self.t.pid))
                stack.enter_context(patch('desktop.closing.snapshot',return_value=None if mode=='stale' else self.t))
                stack.enter_context(patch('desktop.closing.time.monotonic',side_effect=[0,1,1.2,2]))
                user.IsWindowEnabled.side_effect = [mode!='disabled',mode!='prompt',True,True]
                user.IsWindow.return_value = mode!='gone'
                user.IsWindowVisible.return_value = mode!='hidden'
                user.PostMessageW.return_value = mode!='fail'
                closing.request('WPS',self.t,lambda:mode=='cancel')
                self.assertTrue(op.finish())
                log = op.path.read_text('utf8')
                self.assertEqual(json.loads(log)['result'],expected)
                self.assertNotIn(self.t.title,log)
                if mode in ('stale','cancel','disabled'):
                    user.PostMessageW.assert_not_called()
                else:
                    user.PostMessageW.assert_called_once_with(41,0x10,0,0)


if __name__=='__main__':
    unittest.main()
