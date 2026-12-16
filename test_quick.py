import unittest
from unittest.mock import patch,Mock
from xy import request
from xy_quick import match
from xy_web_voice import WebTurn


class QuickTests(unittest.TestCase):
    def test_calc(self):
        self.assertEqual(request(['do','2027-01-01到2027-01-08相隔几天'])['days'],7)
        self.assertEqual(request(['do','2027-01-01 2天前'])['date'],'2026-12-30')
        self.assertEqual(request(['do','比价 甲=30;乙=28'])['ranked'][0]['name'],'乙')
        self.assertEqual(request(['do','日期 2027-02-30 +7'])['status'],'invalid_arguments')

    def test_chrome(self):
        with patch('xy_chrome.executable',return_value='chrome'),patch('xy_chrome.subprocess.Popen') as open_:
            for cmd,url in [('打开邮箱','https://mail.google.com/'),('请帮我打开 GitHub。','https://github.com/'),
                            ('搜索 Python 教程','https://www.bing.com/search?q=Python+%E6%95%99%E7%A8%8B')]:
                open_.reset_mock()
                self.assertEqual(request(['do',cmd])['status'],'requested')
                open_.assert_called_once_with(['chrome',url])

    def test_ambiguous(self):
        with patch('xy_local.execute') as action:
            for cmd in ['不要打开邮箱','打开邮箱然后发信','搜索','搜索我的密码','搜索机票并下单',
                        '搜索 Python，打开官网','打开 https://example.com/delete','点击按钮',
                        '打开邮箱\n发送','撤销改名','打开邮箱？','搜索 token','搜索 13812345678']:
                self.assertEqual(request(['do',cmd])['status'],'blocked',cmd)
            self.assertEqual(request(['do','打开邮箱'],object())['status'],'blocked')
            action.assert_not_called()

    def test_voice_once(self):
        event=dict(type='conversation.item.input_audio_transcription.completed',item_id='a',transcript='打开邮箱。')
        t=WebTurn(fast=True)
        t.submitted=1
        t.event(dict(type='input_audio_buffer.committed',item_id='a'))
        with patch('xy_quick.execute',return_value=dict(status='requested')) as run:
            self.assertIsNone(t.quick_result(dict(event,item_id='b')))
            self.assertIsNone(t.quick_result(dict(event,type='conversation.item.input_audio_transcription.delta')))
            self.assertEqual(t.quick_result(event),'local_requested')
            self.assertIsNone(t.quick_result(event))
            run.assert_called_once()

    def test_late_off_cancel(self):
        event=dict(type='conversation.item.input_audio_transcription.completed',item_id='a',transcript='打开邮箱')
        with patch('xy_quick.execute') as run:
            for fast,responded in [(False,False),(True,True),(True,False)]:
                t=WebTurn(fast=fast)
                t.submitted=1
                t.input_id='a'
                t.responded=responded
                t.poll=Mock(side_effect=KeyboardInterrupt)
                if fast and not responded:
                    with self.assertRaises(KeyboardInterrupt):
                        t.quick_result(event)
                else:
                    self.assertIsNone(t.quick_result(event))
            run.assert_not_called()
        self.assertIsNone(match('搜索 Python',speech=True))
        self.assertIsNone(match('打开 https://example.org',speech=True))
