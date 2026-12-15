from unittest import TestCase
from desktop.trial_metrics import pair,stats


class Pairing(TestCase):
    def setUp(self):
        self.a = dict(app='Demo',action='找到',feature='设置',phase='a',result='found',elapsed_ms=100)
        self.b = dict(self.a,phase='b',elapsed_ms=20)

    def test_lost_is_not_offset_by_different_feature(self):
        with self.assertRaises(ValueError):
            pair([self.a,dict(self.b,feature='菜单')],'a','b')

    def test_duplicate_rejected(self):
        with self.assertRaises(ValueError):
            pair([self.a,self.b,self.b],'a','b')

    def test_short_failure_not_used_in_median(self):
        rows = [self.a,self.b,dict(self.a,feature='菜单'),
                dict(self.b,feature='菜单',result='missing',elapsed_ms=1)]
        passed,times = stats(pair(rows,'a','b'))
        self.assertEqual(len(passed),1)
        self.assertEqual(times,[100,20])
