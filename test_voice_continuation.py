"""Synthetic PCM and Realtime events only. No credentials or network."""
import unittest
from unittest.mock import Mock,patch
import numpy as np
from PySide6.QtCore import QCoreApplication
from playback_reference import PlaybackReference
from voice_continuation import SearchContinuation
from qwen_live import Live


class AudioTests(unittest.TestCase):
    def test_reference(self):
        rng=np.random.default_rng(12)
        speaker=rng.normal(0,3000,14400).astype('<i2')
        ref=PlaybackReference()
        other=rng.normal(0,1700,640).astype('<i2')
        self.assertEqual(ref.clean(other.tobytes()),other.tobytes())
        ref.written(speaker.tobytes())
        for delay in (1050,1051,1052):
            samples=np.interp(np.arange(640)*1.5+delay,np.arange(14400),speaker)
            echo=(samples*.28).astype('<i2')
            residual=np.frombuffer(ref.clean(echo.tobytes()),dtype='<i2')
            self.assertLess(np.std(residual),np.std(echo)*.02)
            mixed=(other+echo).tobytes()
            self.assertEqual(ref.clean(mixed),mixed)
        self.assertEqual(ref.clean(other.tobytes()),other.tobytes())
        ref.last-=1
        self.assertEqual(ref.clean(echo.tobytes()),echo.tobytes())


class SpeechTests(unittest.TestCase):
    def setUp(self):
        self.app=QCoreApplication.instance() or QCoreApplication([])
        self.q=Live()
        self.q.active=True
        self.q.audio=Mock()
        self.nav=Mock()
        self.q.navigate.connect(self.nav)
        self.words=[]
        self.q.turn.connect(lambda role,text:self.words.append((role,text)))

    def emit(self,t,**fields):
        self.q.handle_event(dict(type=t,**fields))

    def begin(self,key):
        for part in ('speech_started','committed'):
            self.emit('input_audio_buffer.'+part,item_id=key)

    def hear(self,key,text):
        self.emit('conversation.item.input_audio_transcription.completed',item_id=key,transcript=text)

    def reply(self,key,text,search=False):
        self.emit('response.created',response=dict(id=key))
        self.emit('response.audio_transcript.delta',response_id=key,delta=text)
        output=[dict(type='function_call',call_id=key,name='browser_open',
                     arguments=dict(target='搜索 展览'))] if search else []
        self.emit('response.done',response=dict(id=key,output=output))

    def test_wait_for_noun_then_search_once(self):
        self.begin('a')
        self.reply('r1','正在搜索',True)
        self.nav.assert_not_called()
        self.hear('a','帮我搜展览，要那种就是。')
        self.nav.assert_not_called()
        self.begin('b')
        self.hear('b','摄影。')
        self.reply('r2','再搜一遍',True)
        self.nav.assert_called_once()
        key,target=self.nav.call_args.args
        self.assertEqual(target,'搜索 摄影展览')
        self.q.answer(key,dict(status='loaded'))
        self.assertIsNone(self.q.pending)
        self.assertTrue(all(role=='user' for role,_ in self.words))

    def test_stop_and_stale(self):
        for phrase in ('取消','打开网页','我不想搜了','我的电话号码','只在必应查','好了','拜拜'):
            s=SearchContinuation()
            self.assertTrue(s.feed('搜索展览，就是')[1])
            self.assertFalse(s.feed(phrase)[0])
        s=SearchContinuation()
        s.feed('搜索展览，就是')
        s.until=0
        self.assertFalse(s.feed('摄影')[0])
        self.begin('a')
        self.hear('a','搜索展览，就是')
        self.q.cut()
        self.begin('b')
        self.hear('b','摄影')
        self.nav.assert_not_called()

    def test_echo_and_emphasis(self):
        self.reply('r0','嗯，那就先这样。')
        self.begin('a')
        self.hear('a','那就先这样。')
        self.reply('r1','收到。',True)
        self.nav.assert_not_called()
        self.assertEqual(len(self.words),1)
        self.begin('b')
        self.hear('b','请继续介绍。')
        self.reply('r2','你问的是黑客松？')
        self.begin('c')
        self.hear('c','黑客松。')
        self.assertEqual(self.words[-1],('user','黑客松。'))
        self.assertEqual(self.q.sources.search_target('搜索 黑克松比赛'),'搜索 黑客松比赛')
