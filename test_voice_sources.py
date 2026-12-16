"""Offline events only. Neither a microphone nor an API key is used."""
from types import SimpleNamespace
from unittest.mock import Mock
from PySide6.QtCore import QUrl, QCoreApplication
from qwen_live import Live, session
from voice import Voice
from voice_sources import RestrictedSites
from web_actions import target


def test_voice_sources():
    app=QCoreApplication.instance() or QCoreApplication([])
    q=Live()
    q.active=True
    q.answer=Mock()
    def start(goal,reason='challenge'):
        q.handle_event(dict(type='input_audio_buffer.speech_started',item_id='new'))
        q.handle_event(dict(type='conversation.item.input_audio_transcription.completed',
                            item_id='old',transcript='查询公开新闻，不限来源'))
        if goal:
            q.handle_event(dict(type='conversation.item.input_audio_transcription.completed',
                                item_id='new',transcript=goal))
        return blocked('www.example.org',reason)

    def blocked(host,reason):
        q.pending='call'
        view=SimpleNamespace(url=lambda:QUrl('https://'+host+'/article'))
        w=SimpleNamespace(web=view,replan=SimpleNamespace(review_view=None))
        Voice.deliver(SimpleNamespace(cloud=q,w=w),'call',dict(status='waiting_for_user',reason=reason))
        return q.answer.call_args.args[1]['status']

    assert 'input_audio_transcription' not in session()
    for goal in ['', '打开新闻', '查我的账户', '查官网公布的结果', '只在百度查天气', '查订单', '继续']:
        assert start(goal)=='waiting_for_user'
    assert start('查一下明天北京的天气','login')=='waiting_for_user'
    assert start('查一下明天北京的天气')=='alternative_available'
    s=q.sources
    def allowed(t):
        return s.allowed(s.view,target(t,None),t)
    assert allowed('必应 搜索 北京天气')
    assert not any(map(allowed,['https://m.example.org','https://localhost','https://other.net/login',
                                 'https://other.net/?token=abc','https://other.net/?q=abc']))
    req=Mock()
    req.requestUrl.return_value=QUrl('https://m.example.org/')
    RestrictedSites(None,s.blocked).interceptRequest(req)
    req.block.assert_called_once_with(True)
    s.remaining-=1
    assert blocked('www.bing.com','denied')=='alternative_available'
    assert not allowed('必应 搜索 北京天气') and allowed('百度 搜索 北京天气')
    s.remaining-=1
    assert blocked('www.baidu.com','challenge')=='waiting_for_user'
    q.cut()
    assert not s.goal and not s.view


if __name__=='__main__':
    test_voice_sources()
    print('PASS: offline Qwen source decisions and redirect guard')
