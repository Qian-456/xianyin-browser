import unittest
from unittest.mock import patch
from desktop import feature_run as fr
from bench_basic import queue


class Discovery(unittest.TestCase):
    def test_union_excludes_fixed_and_unknown(self):
        self.assertEqual(queue(['视图','私人内容','菜单'],['文件','视图','设置']),sorted(['视图','文件']))

    def test_switch_only(self):
        with patch.object(fr,'windows',return_value=[(10,1),(20,1)]),patch.object(fr,'exposed',return_value=False), \
             patch.object(fr.native,'pid',return_value=1),patch.object(fr.native.u,'IsIconic',return_value=True):
            self.assertEqual(fr.switch_target('WPS'),(10,1))
            self.assertEqual(fr.select_window('WPS'),(None,2))

    def test_no_duplicate_launch(self):
        with patch.object(fr,'windows',return_value=[(10,1)]),patch('desktop.app_launch.launch') as launch:
            self.assertEqual(fr.prepare('WPS','x',lambda:False),'existing')
            self.assertEqual(fr.prepare('WPS','x',lambda:True),'stopped')
            launch.assert_not_called()

    def test_worker_stop_before_launch(self):
        from desktop.feature_worker import Worker
        worker = Worker()
        self.assertEqual(worker.request([],lambda:True),['stopped'])
        self.assertIsNone(worker.proc)

    def test_dead_worker_discarded(self):
        from desktop.feature_worker import Worker
        worker = Worker()
        try:
            self.assertEqual(worker.request([],lambda:False),['provider'])
            self.assertIsNone(worker.proc)
        finally:
            worker.close()

    def test_semantics(self):
        from desktop.feature_probe import classify
        from desktop.features import parse
        self.assertEqual(classify(50000,'Settings and more (Alt+F)'),'菜单')
        self.assertEqual(classify(50000,'','菜单'),'菜单')
        self.assertEqual(classify(50004,'','','search_box'),'搜索框')
        self.assertEqual(classify(50000,'搜索'),'查找按钮')
        self.assertEqual(classify(50004,'Address and search bar'),'地址栏')
        self.assertIsNone(classify(50004,'设置'))
        self.assertIsNone(classify(50000,'清除设置','','settingsButton'))
        self.assertIsNone(parse('打开微信的关注'))
        self.assertEqual(parse('找到微信的关注').feature,'关注')

    def test_probe_read_only(self):
        from desktop.feature_probe import read_key
        from types import SimpleNamespace
        node = SimpleNamespace(CurrentHelpText='Settings and more',CurrentAutomationId='')
        self.assertEqual(read_key(node,50000,''),'菜单')
        self.assertEqual(read_key(node,50000,'搜索'),'查找按钮')
        self.assertIsNone(read_key(node,50004,'地址不明'))

    def test_legacy_fallback(self):
        from desktop.feature_probe import read_key
        from types import SimpleNamespace
        node = SimpleNamespace(CurrentHelpText='',CurrentAutomationId='',
                               GetCurrentPropertyValue=lambda p:'主菜单' if p==30092 else '')
        self.assertEqual(read_key(node,50000,''),'菜单')
        self.assertIsNone(read_key(node,50000,'无关按钮'))

    def test_fresh_and_cached_match(self):
        from desktop.feature_probe import read_key
        from types import SimpleNamespace
        node = SimpleNamespace(CachedHelpText='主菜单',CachedAutomationId='',
                               CurrentHelpText='设置',CurrentAutomationId='')
        self.assertEqual(read_key(node,50000,'',True),'菜单')
        self.assertEqual(read_key(node,50000,''),'设置')

    def test_shell_scope(self):
        from desktop.feature_probe import embedded_allowed
        with patch.object(fr,'process_name',return_value='chrome.exe'):
            self.assertFalse(embedded_allowed(1,'找到',0))
        with patch.object(fr,'process_name',return_value='app.exe'):
            self.assertTrue(embedded_allowed(1,'列出',0))
            self.assertFalse(embedded_allowed(1,'打开',0))
            self.assertFalse(embedded_allowed(1,'找到',1))

    def test_menu_specificity_keeps_ties(self):
        from desktop.feature_probe import narrow_menu
        from types import SimpleNamespace
        a,b,c = [(50000,SimpleNamespace(CurrentName=n)) for n in ('更多','主菜单','Main Menu')]
        self.assertEqual(narrow_menu([a,b]),[b])
        self.assertEqual(narrow_menu([a,b,c]),[b,c])
        self.assertEqual(narrow_menu([a,a]),[a,a])

    def test_caption_requires_single_text_child(self):
        from unittest.mock import Mock
        from desktop.feature_probe import caption
        text = Mock(CurrentControlType=50020,CurrentIsPassword=False,CurrentIsOffscreen=False,
                    CurrentIsEnabled=True,CurrentName='设置')
        node = Mock()
        kids = node.FindAll.return_value
        kids.Length = 1
        kids.GetElement.return_value = text
        self.assertEqual(caption(node,None),'设置')
        kids.Length = 2
        self.assertIsNone(caption(node,None))
        kids.Length = 1
        text.CurrentIsPassword = True
        self.assertIsNone(caption(node,None))

    def test_handoff_is_observation_only(self):
        from desktop import handoff
        from desktop.features import Request as fr_request
        with patch.object(handoff,'exposed',return_value=True),patch.object(handoff,'process_name',return_value='chrome.exe'), \
             patch.object(fr.native,'title',return_value='其他标签 - Chrome'):
            self.assertFalse(handoff.visible_host('网址导航',1))
            self.assertEqual(handoff.observe('网址导航','x',lambda:True),'no_link')
            self.assertEqual(fr.perform(fr_request('网址导航','找到','菜单'),lambda:False),['launcher'])

    def test_identifier_requires_entire_semantic_token(self):
        from desktop.feature_probe import classify
        self.assertEqual(classify(50000,'','','btnMainMenu'),'菜单')
        self.assertEqual(classify(50004,'','','SearchLineEdit'),'搜索框')
        self.assertEqual(classify(50000,'','','SearchBtn'),'查找按钮')
        self.assertIsNone(classify(50000,'','','resetSettingsButton'))
        self.assertIsNone(classify(50000,'','','deleteMenuButton'))

    def test_raw_fallback_is_bounded(self):
        from desktop.feature_probe import raw_fallback
        self.assertTrue(raw_fallback(False,'列出',set(),False,0))
        self.assertFalse(raw_fallback(True,'列出',set(),False,0))
        self.assertFalse(raw_fallback(False,'打开',set(),False,0))
        self.assertFalse(raw_fallback(False,'找到',{'菜单'},False,0))
        self.assertFalse(raw_fallback(False,'列出',set(),True,0))
    def test_ocr_repeats_and_app_isolation(self):
        from desktop import feature_ocr as ocr
        from desktop.feature_probe import classify
        import tempfile
        from pathlib import Path
        from PIL import Image
        tile = Image.new('RGB',(80,30),'white')
        with tempfile.TemporaryDirectory() as folder,patch.object(ocr,'library',return_value=Path(folder)), \
             patch.object(ocr,'recognize',return_value=['菜单']) as infer:
            self.assertEqual(ocr.resolve([tile,tile],classify,'a'),(['菜单','菜单'],1))
            self.assertEqual(ocr.resolve([tile],classify,'a'),(['菜单'],0))
            self.assertEqual(ocr.resolve([tile],classify,'b'),(['菜单'],1))
            tile.putpixel((1,1),(0,0,0))
            self.assertEqual(ocr.resolve([tile],classify,'a'),(['菜单'],1))
            self.assertEqual(infer.call_count,3)
            self.assertTrue(all(p.read_text('utf8')=='菜单' for p in Path(folder).iterdir()))
