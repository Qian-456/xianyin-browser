"""Synthetic, offline workflows spanning the CLI and desktop adapters."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from desktop.file_tools import notes
from evaluation.file_planner import execute


class Workflows(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def batch(self, *actions):
        got = execute(self.root, actions)
        self.assertIsNone(got['error'])
        self.assertEqual(got['completed'], len(actions))
        return got

    def test_filter_sort_package(self):
        data = 'id,region,total\n001,E,37.5\n002,W,130\n003,E,100\n004,E,100.01\n'
        src = self.root/'orders.csv'
        src.write_bytes(data.encode())
        self.batch(dict(op='mkdir', dst='delivery'),
                   dict(op='csv_report', src='orders.csv', dst='delivery/report.ods',
                        group_by='region', amount='total', minimum='100'),
                   dict(op='zip', files=['delivery/report.ods', 'orders.csv'], dst='result.zip'))
        with ZipFile(self.root/'result.zip') as z:
            self.assertEqual(z.read('orders.csv'), data.encode())
            self.assertEqual(z.read('report.ods'), (self.root/'delivery/report.ods').read_bytes())
        with ZipFile(self.root/'delivery/report.ods') as z:
            tables = ET.fromstring(z.read('content.xml')).findall('.//{*}table')
            summary, details = [[''.join(p.itertext()) for p in t.findall('.//{*}p')] for t in tables]
        self.assertEqual(summary[-2:], ['3','330.01'])
        self.assertEqual(details[3::3], ['002','004','003'])

    def test_notes_move_and_backup(self):
        content = '# 计划\n- [x] 下载\n- [ ] 核验\n~~~\n- [ ] 伪待办\n~~~'
        self.batch(dict(op='mkdir', dst='归档/本 周'),
                   dict(op='write_text', dst='计划.txt', text=content),
                   dict(op='move', src='计划.txt', dst='归档/本 周/计划.txt'),
                   dict(op='copy', src='归档/本 周/计划.txt', dst='副本.txt'))
        self.assertFalse((self.root/'计划.txt').exists())
        self.assertEqual((self.root/'副本.txt').read_text('utf8'), content)
        self.assertEqual(notes(self.root/'副本.txt'), '标题 1 · 已完成 1 · 待办 1\n计划\n□ 核验')

    def test_recover_missing_parent_without_repeating_write(self):
        result = execute(self.root, [
            dict(op='write_text', dst='a.txt', text='draft'),
            dict(op='copy', src='a.txt', dst='data/a.txt'),
            dict(op='move', src='a.txt', dst='wrong.txt')])
        self.assertEqual((result['completed'], result['error']), (1, 'FileNotFoundError'))
        self.batch(dict(op='mkdir', dst='data'), dict(op='copy', src='a.txt', dst='data/a.txt'))
        self.assertEqual((self.root/'data/a.txt').read_bytes(), b'draft')
        self.assertFalse((self.root/'wrong.txt').exists())

    def test_duplicate_names_keep_both_versions(self):
        for name in ('first', 'second'):
            self.batch(dict(op='mkdir', dst=name),
                       dict(op='write_text', dst=name+'/note.txt', text=name))
        result = execute(self.root, [dict(op='zip', files=['first/note.txt','second/note.txt'], dst='both.zip')])
        self.assertEqual(result['error'], 'ValueError')
        self.assertFalse((self.root/'both.zip').exists())
        self.batch(dict(op='copy', src='second/note.txt', dst='v2.txt'),
                   dict(op='zip', files=['first/note.txt','v2.txt'], dst='both.zip'))
        with ZipFile(self.root/'both.zip') as z:
            self.assertEqual([z.read(n) for n in z.namelist()], [b'first', b'second'])

    def test_reject_invalid_amount_no_partial_delivery(self):
        src = self.root/'bad.csv'
        data = b'name,value\nA,20\nB,not-a-number\n'
        src.write_bytes(data)
        result = execute(self.root, [
            dict(op='csv_report', src='bad.csv', dst='bad.ods', group_by='name', amount='value'),
            dict(op='zip', files=['bad.ods'], dst='bad.zip')])
        self.assertEqual(result['completed'], 0)
        self.assertEqual(result['error'], 'ValueError')
        self.assertEqual(list(self.root.iterdir()), [src])
        self.assertEqual(src.read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
