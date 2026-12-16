"""No account, microphone, Chrome, model, or network required."""
import json
import time
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit,parse_qs

from xy import request
import xy_chrome as c


def event(name,cid,args):
    return dict(status='completed',output=[dict(type='function_call',call_id=cid,
                name=name,arguments=json.dumps(args))])


class ChromeTests(unittest.TestCase):
    def setUp(self):
        self.t = c.Turn()
        self.t.submitted = time.monotonic()
        self.send = Mock()
        self.open = event('open_mail','one',{})
        self.draft = dict(recipient='老板',subject='主题 &to=fake',body='你好\n测试&send=1')
        self.preview = event('draft_preview','two',self.draft)

    @patch('xy_chrome.subprocess.Popen')
    @patch('xy_chrome.executable',return_value='chrome.exe')
    def test_direct(self,exe,launch):
        res=request(['assistant','chrome','open','--target','邮箱'])
        self.assertEqual(res['status'],'requested')
        self.assertFalse(res['verified'])
        launch.assert_called_once_with(['chrome.exe',c.HOME])
        self.assertEqual(request(['assistant','chrome','open','--target','https://example.com'])['status'],'invalid_arguments')
        launch.assert_called_once()

    @patch('xy_chrome.executable',return_value=None)
    def test_missing(self,_):
        self.assertEqual(c.open_mail('Gmail')['reason'],'chrome_missing')

    @patch('xy_chrome.launch',return_value=dict(status='requested'))
    def test_dedup(self,launch):
        self.assertIsNone(self.t.process(self.open,self.send))
        self.assertEqual(self.t.process(self.open,self.send),'duplicate_or_missing_id')
        self.assertEqual(self.t.process(self.preview,self.send),'preview')
        launch.assert_called_once_with(c.HOME)
        self.assertEqual(self.send.call_count,2)

    @patch('xy_chrome.launch',return_value=dict(status='requested'))
    def test_confirm(self,launch):
        self.assertEqual(c.compose(self.draft,'')['status'],'cancelled')
        self.assertEqual(c.compose(dict(self.draft,to='x'),'DRAFT')['status'],'invalid_arguments')
        self.assertEqual(c.compose(dict(self.draft,body='\x1b[2J'),'DRAFT')['status'],'invalid_arguments')
        launch.assert_not_called()
        c.compose(self.draft,'DRAFT')
        u = urlsplit(launch.call_args.args[0])
        self.assertEqual(u.hostname,'mail.google.com')
        self.assertEqual(parse_qs(u.query),dict(view=['cm'],fs=['1'],su=[self.draft['subject']],body=[self.draft['body']]))

    @patch('xy_chrome.launch')
    def test_reject(self,launch):
        for item in [dict(self.open,status='cancelled'),self.preview,
                     event('send_email','3',{}),event('open_mail','4',dict(target='x')),
                     dict(self.open,output=self.open['output']*2)]:
            self.assertIn(self.t.process(item,self.send),('incomplete','unexpected'))
        launch.assert_not_called()

    def test_no_session_or_background_mic(self):
        self.assertEqual(request(['assistant','chrome','voice'],window=object())['status'],'blocked')
        with patch('sys.stdin',None):
            self.assertEqual(c.voice()['status'],'blocked')

    def test_no_terminal_consent(self):
        with patch.object(c,'prompt',return_value='no'),patch.object(c,'executable',return_value='chrome.exe'), \
             patch('sys.stdin') as i,patch('sys.stderr') as err,patch.object(c,'run_turn') as start:
            i.isatty.return_value=err.isatty.return_value=True
            self.assertEqual(c.voice()['status'],'cancelled')
            start.assert_not_called()
