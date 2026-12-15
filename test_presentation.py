from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from pptx import Presentation
from pptx.util import Inches, Pt
from evaluation.office_router import dispatch
from xianyin_cli import execute


class PresentationTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root/'report.pptx'
        self.deck = Presentation()
        self.first = self.deck.slides.add_slide(self.deck.slide_layouts[1])
        self.first.shapes.title.text = 'Source'
        self.first.shapes.title.text_frame.paragraphs[0].runs[0].font.size = Pt(33)
        self.second = self.deck.slides.add_slide(self.deck.slide_layouts[1])
        table = self.second.shapes.add_table(2, 2, 0, 0, Inches(2), Inches(1)).table
        table.cell(1, 0).text = 'Keep'
        self.deck.save(str(self.source))

    def batch(self, edits):
        return execute(self.root, dict(actions=[dict(
            op='pptx_edit', src=self.source.name, dst='copy.pptx', edits=edits)]))

    def test_preserve_other_parts_and_verify(self):
        before = self.source.read_bytes()
        result = self.batch([
            dict(slide=2, target='title', text='收入', style_from=1),
            dict(slide=2, target='content', text='概览'),
            dict(slide=2, target='table_row', row=1, values=['甲', '乙'])])
        self.assertEqual(result['completed'], 1)
        self.assertEqual(before, self.source.read_bytes())
        output = self.root/'copy.pptx'
        with ZipFile(self.source) as first, ZipFile(output) as second:
            self.assertEqual(first.namelist(), second.namelist())
            self.assertEqual([p for p in first.namelist() if first.read(p) != second.read(p)],
                             ['ppt/slides/slide2.xml'])
        page = Presentation(str(output)).slides[1]
        self.assertEqual(page.shapes.title.text_frame.paragraphs[0].runs[0].font.size, Pt(33))
        self.assertEqual(page.shapes[-1].table.cell(1, 0).text, 'Keep')

    def test_fail_without_delivery(self):
        for action in (dict(slide=0, target='title', text='x'),
                       dict(slide=2, target='table_row', row=1, values=['a']),
                       dict(slide=2, target='other', text='x')):
            self.assertEqual(self.batch([dict(slide=1, target='title', text='a'), action])['completed'], 0)
            self.assertFalse((self.root/'copy.pptx').exists())

    def test_ambiguous_table(self):
        self.second.shapes.add_table(1, 2, 0, 0, Inches(1), Inches(1))
        self.deck.save(str(self.source))
        action = dict(op='edit', slide=2, target='table_row', row=1, values=['a','b'])
        with self.assertRaises(ValueError):
            dispatch(self.root, self.source.name, action)
        path = dispatch(self.root, self.source.name, dict(action, table=2))
        self.assertTrue(path.exists())
        with self.assertRaises(ValueError):
            dispatch(self.root, self.source.name, dict(action, table=2))


if __name__ == '__main__':
    unittest.main()
