import unittest
from fixture_lane import BASE, permitted, preflight, submission_state, solve
from unittest.mock import Mock


class TestFixtures(unittest.TestCase):
    def test_scope(self):
        self.assertTrue(permitted(BASE+'demo.html'))
        for url in (BASE+'../demo.html', BASE+'demo.html?q=1', BASE.replace('://','://user@')+'demo.html',
                    'https://example.org/demo.html'):
            self.assertFalse(permitted(url))

    def test_groups(self):
        fields=[dict(type='radio',group='a',checked=x) for x in (True,False)]
        snap=dict(status='observed',fields=fields)
        self.assertTrue(preflight(snap))
        fields.append(dict(type='radio',group='b'))
        self.assertFalse(preflight(snap))

    def test_new_success_only(self):
        self.assertEqual(submission_state('', 'Submitted successfully'),'verified')
        self.assertNotEqual(submission_state('Success!', 'Success!'),'verified')
        self.assertNotEqual(submission_state('', 'processing'),'verified')

    def test_no_submit(self):
        for state in ('manual','observed'):
            window,trace=Mock(),Mock()
            trace.data={'observations':[]}
            trace.ask.return_value={'values':{}}
            window.request.return_value=dict(status=state,text='',fields=[dict(type='text',required=True)])
            self.assertIn(solve(window,trace,'test',BASE+'demo.html'),('manual','preflight_failed'))
            self.assertNotIn('submit',[c.args[0] for c in window.request.call_args_list])


if __name__=='__main__':
    unittest.main()
