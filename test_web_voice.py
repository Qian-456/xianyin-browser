import json
import unittest
from unittest.mock import Mock, patch
import xy_web_voice as web


def response(name='search',args=None,cid='one'):
    return dict(status='completed',output=[dict(type='function_call',name=name,
                arguments=json.dumps(args or {'query':'test'}),call_id=cid)])


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.t = web.WebTurn()
        self.send = Mock()

    def run_it(self,r):
        return self.t.process(r,self.send)

    def test_schema(self):
        self.assertEqual(len(self.t.config()['tools']),15)
        for key in web.TOOLS:
            self.assertFalse(web.validate(key,{'script':'x'}))
        self.assertFalse(web.validate('follow',{'index':True}))
        self.assertFalse(web.validate('search',{'query':'\n'}))

    def test_duplicate(self):
        self.t.call = Mock(return_value=dict(status='ok'))
        self.assertIsNone(self.run_it(response()))
        self.assertEqual(self.run_it(response()),'duplicate')
        self.t.call.assert_called_once()
        self.assertEqual(self.send.call_count,2)

    def test_bad_json_and_cancel(self):
        r = response()
        r['output'][0]['arguments']='{'
        self.assertEqual(self.run_it(r),'invalid_arguments')
        self.assertEqual(self.run_it(dict(status='cancelled')),'incomplete')
        self.assertEqual(self.t.steps,[])

    def test_parallel_calls_block(self):
        r = response()
        r['output'] *= 2
        self.assertEqual(self.run_it(r),'tool_limit')

    def test_cancel_before_execution(self):
        self.t.poll = Mock(side_effect=KeyboardInterrupt)
        self.t.call = Mock()
        with self.assertRaises(KeyboardInterrupt):
            self.run_it(response())
        self.t.call.assert_not_called()
        self.send.assert_not_called()

    def test_no_permission(self):
        with patch.object(web,'execute') as execute:
            self.t.active = Mock(return_value=(None,dict(host='example.org')))
            for name in web.WRITE:
                with self.assertRaises(web.ui.Blocked):
                    self.t.call(name,{'field':'example'})
            execute.assert_not_called()
        with self.assertRaises(web.ui.Blocked):
            self.t.call('tabs',{})

    def test_stale(self):
        self.t.window=1
        self.t.bound=(1,(4,),'https://example.org/')
        self.t.identity = Mock(return_value=(1,(5,),'https://example.org/'))
        with patch.object(web.ui,'selected_window'),self.assertRaises(web.ui.Blocked):
            self.t.active()

    def test_link_identity(self):
        self.assertFalse(web.same_target('https://example.org','https://example.com'))
        a='https://www.bing.com/search?q=1'
        self.assertFalse(web.same_target(a,a+'2'))
        self.assertTrue(web.same_target(a,a+'&form=abc'))
        with self.assertRaises(web.ui.Blocked):
            web.pick([{}],0)

    def test_audio_reset(self):
        self.t.event(dict(type='response.audio.delta',delta='AAAA'))
        self.t.event(dict(type='response.created'))
        self.assertFalse(self.t.pcm)
        self.t.event(dict(type='response.audio_transcript.delta',delta='test'))
        self.assertEqual(self.run_it(dict(status='completed')),'missing_audio')
        self.t.event(dict(type='response.audio.delta',delta='AAA='))
        self.assertEqual(self.run_it(dict(status='completed')),'answered')

    def test_chain(self):
        steps=[dict(tool=k,status=v) for k,v in
               [('search','ok'),('follow','verified'),('read','ok')]]
        self.assertTrue(web.complete(steps))
        self.assertFalse(web.complete(steps[::-1]))
        steps[1]['status']='blocked'
        self.assertFalse(web.complete(steps))

    def test_unknown_site_confirmation(self):
        self.t.active = Mock(return_value=(None,dict(host='www.bing.com')))
        self.t.window=2
        self.t.owned={2:'https://www.bing.com/search?q=test'}
        self.t.links=[dict(name='site',url='https://example.org/')]
        with self.assertRaises(web.ui.Blocked):
            self.t.call('follow',dict(index=1))

    def test_denial_stops_requests(self):
        self.assertIsNone(self.run_it(dict(status='completed',output=[
                              dict(type='function_call',name='tabs',call_id='first',arguments='{}')])))
        self.assertTrue(self.t.abort)
        self.assertEqual(self.run_it(response()),'tool_limit')

    def test_rating_is_separate(self):
        from report_web_voice import summarize
        row=dict(status='answered',trial=1,chain=True,end=3000,steps=[],usage=[])
        report=summarize([[row],[row,dict(trial=1,correct=True)]])
        self.assertEqual((report['attempts'],report['complete'],report['rated'],report['correct']),
                         (2,2,1,1))
