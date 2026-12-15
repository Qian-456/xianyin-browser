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
