import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xy_planner import Plan, COMMANDS, diagnosis, rank


class PlannerTests(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(COMMANDS),198)
        for key in COMMANDS:
            self.assertEqual(rank(key)[0],key)
            p = Plan(key)
            self.assertIn(key,p.context()['schemas'])
            self.assertEqual(p.accept(dict(command=key,args={})),(key,{}))

    def test_limits(self):
        p = Plan('冻结首行')
        self.assertIn('office.sheet.xlsx.freeze',p.shown)
        key = p.keys[-1]
        with self.assertRaises(ValueError):
            p.accept(dict(command=key,args={}))
        self.assertIsNone(p.accept(dict(lookup=key)))
        for field in ['confirm','root','unknown','window']:
            with self.assertRaises(ValueError):
                p.accept(dict(command=key,args={field:'x'}))
        p.accept(dict(command=key,args={}))
        p.reject(key,diagnosis(dict(detail='secret.xlsx RGB')))
        self.assertNotIn('secret',str(p.context()))
        with self.assertRaises(ValueError):
            p.accept(dict(command=key,args={}))
        with self.assertRaises(ValueError):
            p.reject(key,'again')

    def test_structure(self):
        from openpyxl import Workbook
        from docx import Document
        from pptx import Presentation
        with TemporaryDirectory() as d:
            f = Path(d)/'sample.xlsx'
            book = Workbook()
            book.active.title = 'Actual'
            book.active['B3'] = 'secret'
            book.save(f)
            p = Plan('sort',f)
            self.assertEqual(p.structure['sheets'][0]['sheet'],'Actual')
            self.assertNotIn('secret',str(p.context()))
            self.assertEqual(p.structure['sheets'][0]['rows'],3)
            f.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                p.context()
            doc = Document()
            doc.add_heading('secret')
            doc.save(f.with_suffix('.docx'))
            self.assertEqual(Plan('bold',f.with_suffix('.docx')).structure['paragraphs'],1)
            ppt = Presentation()
            ppt.slides.add_slide(ppt.slide_layouts[0])
            ppt.save(f.with_suffix('.pptx'))
            self.assertEqual(Plan('style',f.with_suffix('.pptx')).structure['slides'],1)
