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

    def test_separate_setup_record_in_state_probe(self):
        records = [dict(action='启动中心'),self.a,self.b]
        self.assertEqual(len(pair(records,'a','b')),1)

    def test_catalog_requires_every_discovered_action(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from report_interfaces import check_catalog
        with TemporaryDirectory() as folder:
            manifest = dict(operations=[dict(id='1')],actions=[dict(name='导出pdf')])
            (Path(folder)/'Demo.json').write_text(json.dumps(manifest),'utf8')
            rows = [dict(id='1',app='Demo',backend='catalog',feature='能力发现')]
            with self.assertRaises(ValueError):
                check_catalog(Path(folder),rows,['Demo'])
