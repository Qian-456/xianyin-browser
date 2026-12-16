"""Local tests for chimes, status and explicit search choices."""
import unittest
from unittest.mock import Mock,patch
from PySide6.QtCore import QCoreApplication
from qwen_live import Live
from web_actions import target
from call_feedback import tone


class FeedbackTest(unittest.TestCase):
    def test_search(self):
        for words,host in [('搜索 测试','www.bing.com'),('百度 搜索 测试','www.baidu.com'),
                           ('必应 搜索 测试','www.bing.com'),('github 搜索 test','github.com')]:
            self.assertEqual(target(words,None).host(),host)

    def test_engine_override(self):
        for text in ('搜索 C++ & Qt','谷歌搜索 C++ & Qt','Google 搜索 C++ & Qt'):
            url=target(text,None,'google' if text.startswith('搜索') else 'bing')
            self.assertEqual(url.toEncoded().data(),b'https://www.google.com/search?q=C%2B%2B%20%26%20Qt')
        self.assertEqual(target('必应搜索 test',None,'google').host(),'www.bing.com')
        self.assertEqual(target('搜索 test',None,'unknown').host(),'www.bing.com')

    def test_search_reuse(self):
        from voice import Voice
        from voice_sources import VoiceSources
        v=Mock()
        v.go=lambda u:Voice.go(v,u)
        v.loaded=lambda ok:Voice.loaded(v,ok)
        v.clear=lambda:Voice.clear(v)
        s=v.cloud.sources=VoiceSources()
        view=v.w.web
        v.w.gen=1
        url=target('谷歌 搜索 sample',None)
        view.url.return_value=url
        view.page.return_value.isLoading.return_value=False
        with patch('navigation.observe',side_effect=lambda w,cb:cb({'status':'loaded'})) as probe,patch('navigation.remember_link'):
            v.request='first'
            v.go(url)
            v.loaded(True)
            v.request='again'
            v.go(url)
            self.assertEqual(probe.call_count,2)
            view.setUrl.assert_called_once_with(url)
            v.w.gen+=1
            v.request='changed'
            v.go(url)
            self.assertEqual(view.setUrl.call_count,2)
            v.loaded(True)
            s.search_until=0
            v.request='expired'
            v.go(url)
            self.assertEqual(view.setUrl.call_count,3)
            v.loaded(True)
            s.reset()
            v.request='new'
            v.go(url)
            self.assertEqual(view.setUrl.call_count,4)

    def test_cached_cue(self):
        import wave
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from call_feedback import verified_pcm,ding
        self.addCleanup(verified_pcm.cache_clear)
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'local.wav'
            with patch('call_feedback.verified_path',return_value=path),patch('socket.socket.connect',side_effect=AssertionError):
                verified_pcm.cache_clear()
                self.assertEqual(verified_pcm(),ding())
                for rate in (16000,24000):
                    samples=b'\x20\x01'*rate
                    with wave.open(str(path),'wb') as wav:
                        wav.setparams((1,2,rate,0,'NONE','none'))
                        wav.writeframes(samples)
                    verified_pcm.cache_clear()
                    self.assertEqual(verified_pcm(),ding()+samples if rate==24000 else ding())
                path.write_bytes(b'bad')
                verified_pcm.cache_clear()
                self.assertEqual(verified_pcm(),ding())

    def test_cues(self):
        self.assertEqual(len({tone(kind) for kind in ('connected','ended','failed')}),3)
        self.assertEqual(len(tone('connected')),28800)
        app=QCoreApplication.instance() or QCoreApplication([])
        live=Live()
        events=[]
        live.cue.connect(events.append)
        live.ws=Mock()
        live.created=True
        self.assertEqual(live.mode(),'connecting')
        with patch('qwen_live.Audio') as audio:
            a=audio.return_value
            a.playing_until=0
            a.buf=bytearray()
            live.handle_event(dict(type='session.updated'))
            live.handle_event(dict(type='session.updated'))
            self.assertEqual(live.mode(),'listening')
            live.handle_event(dict(type='input_audio_buffer.speech_started',item_id='one'))
            self.assertEqual(live.mode(),'hearing')
            live.handle_event(dict(type='input_audio_buffer.speech_stopped'))
            self.assertEqual(live.mode(),'thinking')
            a.buf.extend(b'pcm')
            self.assertEqual(live.mode(),'speaking')
            live.muted=True
            self.assertEqual(live.mode(),'muted')
            live.close()
            live.close()
        self.assertEqual(events,['connected','ended'])
        live.ws=Mock()
        live.close('连接失败')
        self.assertEqual(events[-1],'failed')
