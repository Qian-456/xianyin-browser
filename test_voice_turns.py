import base64
import unittest
from unittest.mock import Mock
from PySide6.QtCore import QCoreApplication
from qwen_live import Live
from voice_sources import VoiceSources


class VoiceTurns(unittest.TestCase):
    def setUp(self):
        self.app=QCoreApplication.instance() or QCoreApplication([])
        self.q=Live()
        self.q.active=True
        self.q.audio=Mock()
        self.logs=[]
        self.q.turn.connect(lambda *args:self.logs.append(args))

    def event(self,t,**fields):
        self.q.handle_event(dict(type=t,**fields))

    def answer(self,rid,text):
        self.event('response.created',response=dict(id=rid))
        self.event('response.audio.delta',response_id=rid,delta=base64.b64encode(b'wave'))
        self.event('response.audio_transcript.delta',response_id=rid,delta=text)
        self.event('response.done',response=dict(id=rid,status='completed'))

    def test_repeated_confirmation(self):
        for i in range(5):
            self.event('input_audio_buffer.speech_started',item_id=str(i))
            self.answer(str(i),'你想搜这个平台吗？')
        self.assertEqual(len(self.logs),1)
        self.q.audio.play.assert_called_once_with(b'wave')
        self.answer('next','你想搜这个平台吗？还是先看其他结果？')
        self.assertEqual(len(self.logs),2)
        self.assertEqual(self.q.audio.play.call_count,2)

    def test_interrupt_during_thinking(self):
        cb=Mock()
        self.q.navigate.connect(cb)
        self.event('input_audio_buffer.speech_started',item_id='before')
        self.event('response.created',response=dict(id='old'))
        self.event('input_audio_buffer.speech_started',item_id='after')
        for key in ('before','after','after'):
            self.event('conversation.item.input_audio_transcription.completed',item_id=key,transcript='更正搜索词')
        self.event('response.created',response=dict(id='current'))
        self.event('response.done',response=dict(id='old',output=[dict(type='function_call',
                   call_id='late',name='browser_open',arguments=dict(target='搜索 旧目标'))]))
        cb.assert_not_called()
        self.event('response.text.delta',response_id='current',delta='收到')
        for _ in range(2):
            self.event('response.done',response=dict(id='current'))
        self.assertEqual(self.logs,[('user','更正搜索词'),('assistant','收到')])

    def test_public_query(self):
        s=VoiceSources()
        s.goal='帮我搜索北极星最近的新闻。'
        self.assertEqual(s.search_target('搜索 星最近的新闻'),'搜索 北极星最近的新闻')
        s.blocked.add('baidu.com')
        self.assertEqual(s.search_target('必应 搜索 星最近的新闻'),'必应 搜索 北极星最近的新闻')
        s.reset()
        self.assertEqual(s.search_target('搜索 新任务'),'搜索 新任务')
        s.goal='搜索我的邮箱相关信息'
        self.assertEqual(s.search_target('搜索 相关信息'),'搜索 相关信息')
