from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import Mock, patch

from desktop import visual, uia
from desktop.engine import Action, execute
from desktop.service import parse
from desktop.learning import SkillStore


class Execution(TestCase):
    def setUp(self):
        self.target = Mock(hwnd=111)
        self.target.foreground.return_value = True
        self.stop = lambda:False
        self.write = Action('hybrid',1,'NEW')
        self.rows = ['one','two','three']
        self.after = ['one','NEW','three']
        for name in ('desktop.engine.native','desktop.visual','desktop.uia'):
            p = patch(name)
            setattr(self,name.split('.')[-1],p.start())
            self.addCleanup(p.stop)
        self.native.cls.return_value = 'Notepad'

    def test_cancelled_before_action(self):
        r = execute(self.target,self.write,lambda:True)
        self.assertEqual(r.status,'cancelled')
        self.native.read_lines.assert_not_called()

    def test_visual_isolation(self):
        self.visual.read_lines.side_effect = [self.rows,self.rows,self.after]
        r = execute(self.target,parse('纯视觉 替换第2行为NEW'),self.stop)
        self.assertEqual((r.status,r.channel),('verified','visual'))
        self.native.read_lines.assert_not_called()
        self.uia.read_lines.assert_not_called()

    def test_verified_and_noop(self):
        self.native.read_lines.side_effect = [self.rows,self.after,self.after]
        for _ in range(2):
            self.assertEqual(execute(self.target,self.write,self.stop).status,'verified')
        self.native.replace_line.assert_called_once()

    def test_wrong_line_never_replayed(self):
        self.native.read_lines.side_effect = [self.rows,['NEW','two','three']]
        r = execute(self.target,self.write,self.stop)
        self.assertEqual(r.status,'uncertain')
        self.native.replace_line.assert_called_once()
        self.visual.replace_line.assert_not_called()

    def test_visual_delayed_frame_only_reads_again(self):
        self.visual.read_lines.side_effect=[self.rows,self.rows,self.rows,self.after]
        r=execute(self.target,parse('视觉 替换第2行为NEW'),self.stop)
        self.assertEqual(r.status,'verified')
        self.visual.replace_line.assert_called_once()

    def test_changed_target(self):
        self.native.read_lines.return_value = self.rows
        self.target.foreground.side_effect = [True,True,False]
        self.assertEqual(execute(self.target,self.write,self.stop).status,'blocked')
        self.native.replace_line.assert_not_called()

    def test_unknown_write(self):
        self.native.read_lines.return_value = self.rows
        self.native.replace_line.side_effect = TimeoutError
        self.assertEqual(execute(self.target,self.write,self.stop).status,'uncertain')
        self.visual.replace_line.assert_not_called()

    def test_fallback_and_reuse(self):
        self.native.read_lines.side_effect = RuntimeError
        self.uia.read_lines.return_value = self.rows
        with TemporaryDirectory() as root:
            for i in range(2):
                store = SkillStore(Path(root)/'skills.db')
                try:
                    result = execute(self.target, Action('learning'), self.stop,store)
                    self.assertEqual((result.channel,result.reused),('uia',bool(i)))
                finally:
                    store.close()
            self.native.read_lines.assert_called_once()

    def test_background_isolation(self):
        action = parse('后台 混合 替换第2行为NEW')
        self.assertTrue(action.background)
        self.assertEqual(parse('后台 视觉 读取'),Action('visual',background=True))
        self.native.read_lines.side_effect = RuntimeError
        self.assertEqual(execute(self.target,action,self.stop).status,'blocked')
        self.visual.read_lines.assert_not_called()
        self.uia.read_lines.assert_not_called()
        self.target.foreground.assert_not_called()

    def test_background_visual_only(self):
        self.visual.read_background.side_effect=[self.rows,self.rows,self.after]
        r=execute(self.target,parse('后台 纯视觉 替换第2行为NEW'),self.stop)
        self.assertEqual((r.status,r.channel),('verified','visual'))
        self.visual.type_background.assert_called_once()
        self.visual.replace_line.assert_not_called()
        self.native.read_lines.assert_not_called()
        self.uia.read_lines.assert_not_called()

    def test_background_takeover(self):
        self.target.background_ready.side_effect=[True,True,False]
        self.native.read_lines.return_value = self.rows
        self.assertEqual(execute(self.target,parse('后台 学习 替换第2行为NEW'),self.stop).status,'blocked')
        self.native.replace_line.assert_not_called()

    def test_unknown_command(self):
        self.assertIsNone(parse('删除全部'))
        self.assertIsNone(parse('替换第0行为XX'))
        self.assertEqual(parse('读取'),Action('hybrid'))


if __name__=='__main__':
    main()
