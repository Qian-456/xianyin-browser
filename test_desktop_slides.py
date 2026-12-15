"""Self-created fixture tests. No office application or private file is opened."""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase, main
from xml.etree import ElementTree
from zipfile import ZipFile

from desktop.slides import create_demo, read_slides, replace_text


class PresentationFixture(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.src = Path(temp.name) / 'src.pptx'
        self.dest = Path(temp.name) / 'out.pptx'
        self.pages = [['A&B', '草稿'], ['进度', '草稿'], ['重复', '重复']]
        create_demo(self.src, self.pages)
        self.original = self.src.read_bytes()

    def test_one_change(self):
        self.assertEqual(read_slides(self.src), self.pages)
        replace_text(self.src, self.dest, 1, '草稿', '已核对 <OK>')
        self.assertEqual(read_slides(self.dest), [self.pages[0], ['进度', '已核对 <OK>'], self.pages[2]])
        self.assertEqual(self.src.read_bytes(), self.original)
        with ZipFile(self.src) as before, ZipFile(self.dest) as after:
            self.assertIsNone(after.testzip())
            self.assertEqual(before.namelist(), after.namelist())
            self.assertEqual([k for k in before.namelist() if before.read(k) != after.read(k)],
                             ['ppt/slides/slide2.xml'])
            for name in after.namelist():
                ElementTree.fromstring(after.read(name))

    def test_exclusive(self):
        for path in (self.src, create_demo(self.dest)):
            prev = path.read_bytes()
            with self.assertRaises(FileExistsError):
                replace_text(self.src, path, 0, '草稿', '确认')
            self.assertEqual(path.read_bytes(), prev)

    def test_exact_unique(self):
        for i, old in [(0, '草'), (2, '重复'), (-1, '草稿'), (3, '草稿')]:
            with self.assertRaises(ValueError):
                replace_text(self.src, self.dest, i, old, '完成')
            self.assertFalse(self.dest.exists())

    def test_foreign_content(self):
        with ZipFile(self.src,'a') as z:
            z.writestr('ppt/notes.xml', 'unknown')
        with self.assertRaises(ValueError):
            replace_text(self.src, self.dest, 1, '草稿', '确认')
        self.assertFalse(self.dest.exists())


if __name__ == '__main__':
    main()
