from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from xy import request


class Layout(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def call(self, op, src, dst=None, fail=False, **args):
        argv = ['office']+op.split('.')+['--root',str(self.root),'--src',src]
        if dst:
            argv += ['--dst',dst]
        for k,v in args.items():
            argv.extend(['--'+k,str(v)])
        result = request(argv)
        self.assertEqual(result['status'],'error' if fail else ('verified' if dst else 'ok'),result)
        if fail and dst:
            self.assertFalse((self.root/dst).exists())
        return result

    def test_search(self):
        for q,op in [('自动求和','sheet.xlsx.formula'),('读取区域','sheet.xlsx.range'),
                     ('幻灯片背景色','ppt.layout.background'),('双倍行距','doc.docx.spacing')]:
            self.assertEqual(request(['search',q])['items'][0]['path'],'office.'+op)

    def test_sheet(self):
        from openpyxl import Workbook, load_workbook
        book = Workbook()
        book.create_sheet('Other')['A1']='keep'
        book.save(self.root/'a.xlsx')
        original = (self.root/'a.xlsx').read_bytes()
        cmd = 'sheet.xlsx.'
        self.assertEqual(len(self.call(cmd+'inspect','a.xlsx')['data']),2)
        args = dict(sheet='Sheet',area='A1:B2')
        self.call(cmd+'fill','a.xlsx','b.xlsx',matrix='[[3,4],[5,6]]',**args)
        self.assertEqual(self.call(cmd+'range','b.xlsx',**args)['data'],[[3,4],[5,6]])
        self.call(cmd+'style','b.xlsx','c.xlsx',color='FFDD00',**args)
        self.assertEqual(load_workbook(self.root/'c.xlsx').active['B2'].fill.fgColor.rgb,'FFFFDD00')
        self.call(cmd+'fill','a.xlsx','bad.xlsx',True,matrix='[[1]]',**args)
        self.call(cmd+'formula','b.xlsx','bad.xlsx',True,formula='=HYPERLINK("x")',**args)
        self.call(cmd+'range','b.xlsx',fail=True,sheet='Sheet',area='A1:Z100000')
        self.assertEqual(original,(self.root/'a.xlsx').read_bytes())

    def test_recalc(self):
        from openpyxl import Workbook, load_workbook
        book = Workbook()
        book.active.append([3,4])
        book.active.append([7,9])
        book.create_sheet('Other')['A1']='keep'
        book.save(self.root/'a.xlsx')
        result = self.call('sheet.xlsx.formula','a.xlsx','b.xlsx',sheet='Sheet',
                           area='C1:C2',formula='=SUM(A1:B1)')
        self.assertEqual(result['values'],[[7],[16]])
        after = load_workbook(self.root/'b.xlsx')
        self.assertEqual(after.active['C2'].value,'=SUM(A2:B2)')
        self.assertEqual(after['Other']['A1'].value,'keep')
        self.call('sheet.xlsx.formula','a.xlsx','bad.xlsx',True,sheet='Sheet',
                  area='C1',formula='=A1/0')

    def test_doc(self):
        from docx import Document
        doc = Document()
        doc.add_paragraph('first')
        doc.add_paragraph('second')
        doc.save(self.root/'a.docx')
        cmd = 'doc.docx.'
        self.assertEqual(self.call(cmd+'inspect','a.docx')['data'][1]['text'],'second')
        self.call(cmd+'spacing','a.docx','b.docx',index=2,spacing=2)
        self.call(cmd+'style','b.docx','c.docx',index=2,bold='yes',color='AA3300',size=18)
        rows = Document(self.root/'c.docx').paragraphs
        self.assertEqual(rows[1].paragraph_format.line_spacing,2)
        self.assertTrue(rows[1].runs[0].bold)
        self.assertFalse(rows[0].runs[0].bold)
        self.call(cmd+'spacing','a.docx','bad.docx',True,index=0,spacing=1)

    def test_slides(self):
        from pptx import Presentation
        doc = Presentation()
        for title in ('first','second','third'):
            doc.slides.add_slide(doc.slide_layouts[0]).shapes.title.text = title
        doc.save(self.root/'a.pptx')
        cmd = 'ppt.layout.'
        self.assertEqual(self.call(cmd+'inspect','a.pptx',slide=1)['data'][0]['text'],'first')
        self.call(cmd+'background','a.pptx','b.pptx',slide=1,color='AABBCC')
        self.call(cmd+'style','b.pptx','c.pptx',slide=1,shape=1,color='AA3322',size=24,bold='yes')
        self.call(cmd+'reorder','c.pptx','d.pptx',slide=1,index=3)
        slides = Presentation(self.root/'d.pptx').slides
        self.assertEqual([s.shapes.title.text for s in slides],['second','third','first'])
        self.assertEqual(str(slides[2].background.fill.fore_color.rgb),'AABBCC')
        self.assertEqual(slides[2].shapes.title.text_frame.paragraphs[0].runs[0].font.size.pt,24)
        self.call(cmd+'style','a.pptx','bad.pptx',True,slide=1,shape=9,bold='no')
