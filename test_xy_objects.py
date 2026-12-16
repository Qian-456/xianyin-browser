"""Synthetic office artifacts only, invoked via the current command parser."""
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from xy import request


class Objects(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_op(self, path, fail=False, **args):
        ext = {'sheet':'xlsx','ppt':'pptx','doc':'docx'}[path.split('.')[0]]
        src = self.root/('in.'+ext)
        dst = self.root/('out.'+ext)
        before = src.read_bytes()
        argv = ['office',*path.split('.'),'--root',str(self.root),'--src',src.name,'--dst',dst.name]
        for k,v in args.items():
            argv.extend(['--'+k.replace('_','-'),str(v)])
        r = request(argv)
        self.assertEqual(src.read_bytes(),before)
        self.assertEqual(r['status'],'error' if fail else 'verified',r)
        self.assertEqual(dst.exists(),not fail)
        return dst

    def book(self):
        from openpyxl import Workbook
        b = Workbook()
        for row in [('Dept','Cost'),('East',5),('West',8),('East',9)]:
            b.active.append(row)
        b.create_sheet('Other')['A1']='keep'
        b.save(self.root/'in.xlsx')
        return dict(sheet='Sheet',area='A1:B4')

    def test_pivot(self):
        from openpyxl import load_workbook
        a = self.book()
        self.run_op('sheet.xlsx.pivot',True,**a,group_by='Dept',amount='Cost',name='Other')
        dst = self.run_op('sheet.xlsx.pivot',**a,group_by='Dept',amount='Cost',name='Totals')
        b = load_workbook(dst)
        self.assertEqual(len(b['Totals']._pivots),1)
        self.assertEqual(b['Other']['A1'].value,'keep')
        rows = dict((r[0],r[1]) for r in b['Totals'].values if r[0] in ('East','West'))
        self.assertEqual(rows,{'East':14,'West':8})

    def test_notes_append(self):
        load = self.slides()
        deck = load(self.root/'in.pptx')
        deck.slides[0].notes_slide.notes_text_frame.text = 'keep'
        deck.save(self.root/'in.pptx')
        dst = self.run_op('ppt.layout.notes',slide=1,text='new')
        self.assertEqual(load(dst).slides[0].notes_slide.notes_text_frame.text,'keep\nnew')

    def test_router(self):
        from evaluation.office_router import dispatch, action_catalog
        from openpyxl import load_workbook
        params = self.book()
        action = dict(op='edit',command='office.sheet.xlsx.chart',
                      args=dict(**params,cell='D1',kind='column',text='Totals'))
        self.assertIn(action['command'],action_catalog('.xlsx'))
        for invalid in [dict(action,command='file.move'),
                        dict(action,args=dict(**action['args'],dst='escape.xlsx'))]:
            with self.assertRaises(ValueError):
                dispatch(self.root,'in.xlsx',invalid)
        dst = dispatch(self.root,'in.xlsx',action)
        self.assertEqual(load_workbook(dst).active._charts[0].type,'col')
        self.assertFalse(load_workbook(self.root/'in.xlsx').active._charts)

    def test_lookup(self):
        for q,op in [('数据透视表','pivot'),('折线图','chart'),('跨表复制','copy-range'),
                     ('添加文本框','textbox'),('演讲者备注','notes'),('文档表格','table'),('编号列表','list-items')]:
            self.assertEqual(request(['search',q])['items'][0]['path'].split('.')[-1],op)

    def test_chart(self):
        from openpyxl import load_workbook
        dst = self.run_op('sheet.xlsx.chart',**self.book(),cell='E2',kind='line',text='Costs')
        chart = load_workbook(dst).active._charts[0]
        self.assertEqual(chart.title.tx.rich.p[0].r[0].t,'Costs')
        self.assertTrue(chart.series[0].val.numRef.f.endswith('$B$2:$B$4'))

    def test_copy(self):
        from openpyxl import load_workbook
        a = self.book()
        self.run_op('sheet.xlsx.copy-range',True,**a,cell='A1',target='Other')
        dst = self.run_op('sheet.xlsx.copy-range',**a,cell='C1',target='Other')
        self.assertEqual(load_workbook(dst)['Other']['D4'].value,9)

    def slides(self):
        from pptx import Presentation
        deck = Presentation()
        deck.slides.add_slide(deck.slide_layouts[6])
        deck.save(self.root/'in.pptx')
        return Presentation

    def test_textbox(self):
        load = self.slides()
        a = dict(slide=1,y=8,mm=45,height=12,text='Summary')
        self.run_op('ppt.layout.textbox',True,x=999,**a)
        dst = self.run_op('ppt.layout.textbox',x=10,**a)
        self.assertEqual(load(dst).slides[0].shapes[0].text,'Summary')

    def test_notes(self):
        load = self.slides()
        dst = self.run_op('ppt.layout.notes',slide=1,text='Explain')
        self.assertEqual(load(dst).slides[0].notes_slide.notes_text_frame.text,'Explain')

    def word(self):
        from docx import Document
        doc = Document()
        doc.add_paragraph('keep')
        doc.save(self.root/'in.docx')
        return Document

    def test_table(self):
        load = self.word()
        self.run_op('doc.docx.table',True,matrix='[["a"],["b","c"]]')
        doc = load(self.run_op('doc.docx.table',matrix='[["A","B"],["X","Y"]]'))
        self.assertEqual(doc.tables[0].cell(1,1).text,'Y')
        self.assertEqual(doc.paragraphs[0].text,'keep')

    def test_list(self):
        load = self.word()
        doc = load(self.run_op('doc.docx.list-items',values='["one","two"]',kind='number'))
        self.assertEqual(doc.paragraphs[-1].style.name,'List Number')
        self.assertEqual([p.text for p in doc.paragraphs],['keep','one','two'])
