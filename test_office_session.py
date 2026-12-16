import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from office_session import Session
from prompt_clock import clock_hint


class ClockTests(TestCase):
    def test_clock(self):
        from qwen_live import Live
        obj=Mock(created=False,active=False)
        obj.parent.return_value=None
        now=datetime(2026,12,31,0,1,tzinfo=timezone(timedelta(hours=8)))
        self.assertIn('星期四 UTC+08:00',clock_hint(now))
        self.assertNotEqual(clock_hint(now),clock_hint(now.astimezone(timezone.utc)))
        with patch('qwen_live.local_time',return_value=now) as clock:
            Live.handle_event(obj,{'type':'session.created'})
            obj.active=True
            for minutes in [1,100,1200,1438,1439,1441]:
                clock.return_value=now+timedelta(minutes=minutes)
                Live.handle_event(obj,{'type':'input_audio_buffer.speech_started'})
        self.assertEqual(obj.send.call_count,2)
        last=obj.send.call_args.kwargs['session']['instructions']
        self.assertIn('2027-01-01',last)
        self.assertNotIn('2026-12-31',last)

    def test_planner(self):
        from planning_model import decide
        net=Mock()
        with patch('planning_model.local_time',return_value=datetime(2027,1,1,tzinfo=timezone.utc)):
            decide(net,'dummy','task',[],{},Mock())
        ctx=json.loads(json.loads(net.post.call_args.args[1])['messages'][1]['content'])
        self.assertEqual((ctx['today'],ctx['weekday'],ctx['utc_offset']),('2027-01-01',5,'+0000'))


class OfficeSessionTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.docs=[]
        for i in range(2):
            p=self.root/(str(i)+'.xlsx')
            p.touch()
            self.docs.append(('sheet',SimpleNamespace(FullName=str(p),Windows=SimpleNamespace(Count=1),ReadOnly=False)))
        self.cmd=dict(op='write',range='B2',values='[[35]]')

    @patch('office_session.sheet_op')
    def test_selection(self,call):
        preview=patch('office_session.reveal',return_value=dict(maximized=False,foreground=False))
        preview.start()
        self.addCleanup(preview.stop)
        session=Session(self.root,'wps',self.docs)
        self.assertEqual(session.apply(self.cmd)['status'],'blocked')
        call.assert_not_called()
        session.apply(dict(op='use',id='2'))
        call.side_effect=[None,((35,),),None,((34,),)]
        self.assertEqual(session.apply(self.cmd)['status'],'verified')
        self.assertEqual(session.apply(self.cmd)['status'],'unverified')
        self.assertTrue(all(a.args[0] is self.docs[1][1] for a in call.call_args_list))
        self.docs[1][1].Windows.Count=0
        self.assertEqual(session.apply(self.cmd)['reason'],'stale_session')
        self.assertEqual(call.call_count,4)

    def test_single(self):
        session=Session(self.root,'microsoft',self.docs[:1])
        self.assertTrue(session.listing()['sessions'][0]['selected'])
        self.docs[0][1].ReadOnly=True
        self.assertEqual(session.apply(self.cmd)['reason'],'read_only')
        with self.assertRaises(ValueError):
            session.apply(dict(self.cmd,src='bad'))
        self.docs[0][1].FullName=self.docs[1][1].FullName
        self.assertEqual(session.apply(self.cmd)['reason'],'stale_session')
