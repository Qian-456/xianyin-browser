"""Synthetic file and OOXML round trips using the public command parser."""
import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from xy import request


class Basics(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def call(self, command, expected='verified', **kwargs):
        argv = command.split('.')+['--root',str(self.root)]
        for k,v in kwargs.items():
            argv.extend(['--'+k,str(v)])
        result = request(argv)
        self.assertEqual(result['status'],expected,result)
        return result

    def test_lookup(self):
        from xy_search import ALIASES, COMMANDS
        self.assertFalse(ALIASES.keys()-COMMANDS.keys())
        for path in COMMANDS:
            self.assertEqual(request(['search',path])['items'][0]['path'],path)
        for q,target in [('找一下下载按钮','web.element.locate'),('撤销批量重命名','file.undo'),
                         ('网页上找关键词','web.page.find'),('冻结首行','office.sheet.xlsx.freeze'),('圈出按钮','desktop.guide.circle'),
                         ('按大小找文件','file.find'),('PPT 图片居中','office.ppt.image.align'),
                         ('网页搜索结果','web.search.results'),('word 字号','office.doc.docx.font'),
                         ('批量重命名','file.batch'),('web.page.extract','web.page.extract')]:
            result = request(['search',q,'--limit','1'])
            self.assertEqual(result['items'][0]['path'],target,q)
        self.assertFalse(request(['search','xyz987654'])['items'])
        self.assertEqual(request(['search','文件','--limit','0'])['status'],'error')

    def test_files(self):
        for name in ('a','bb'):
            (self.root/name).write_bytes(name.encode())
        found = self.call('file.find','ok',date=date.today(),order='size',limit=1)
        self.assertEqual(found['data'][0]['path'],'bb')
        self.call('file.rename',src='bb',dst='b')
        names = json.dumps(['a','b'])
        (self.root/'xb').touch()
        self.call('file.batch','error',files=names,prefix='x')
        self.assertTrue((self.root/'a').exists())
        result = self.call('file.batch',files=names,prefix='y')
        self.call('file.undo',receipt=json.dumps(result['receipt']))
        self.assertEqual((self.root/'b').read_bytes(),b'bb')
        self.call('file.rename','error',src='a',dst='../blocked')

    def test_changed(self):
        (self.root/'a').touch()
        result = self.call('file.batch',files='["a"]',prefix='x')
        (self.root/'xa').write_bytes(b'changed')
        self.call('file.undo','error',receipt=json.dumps(result['receipt']))
        self.assertTrue((self.root/'xa').exists())

    def test_sheet(self):
        from openpyxl import Workbook, load_workbook
        wb = Workbook()
        for row in [('name','price'),('A',2),('B',9)]:
            wb.active.append(row)
        wb.save(self.root/'in.xlsx')
        params = dict(src='in.xlsx',sheet='Sheet')
        base = 'office.sheet.xlsx.'
        self.assertEqual(self.call(base+'read','ok',cell='B2',**params)['data'],2)
        self.call(base+'write',dst='w.xlsx',cell='B2',value='11',**params)
        self.call(base+'freeze',dst='f.xlsx',**params)
        self.call(base+'filter',dst='h.xlsx',column='A',value='B',**params)
        self.call(base+'sort',dst='s.xlsx',column='B',order='desc',**params)
        def view(name):
            return load_workbook(self.root/(name+'.xlsx')).active
        self.assertEqual(view('s')['A2'].value,'B')
        self.assertEqual(view('w')['B2'].value,11)
        self.assertEqual(view('in')['B2'].value,2)
        self.assertEqual(view('f').freeze_panes,'A2')
        self.assertTrue(view('h').row_dimensions[2].hidden)
        self.call(base+'write','error',dst='n.xlsx',cell='A1',value='=1',**params)
        wb.active['B2']='=1'
        wb.save(self.root/'in.xlsx')
        self.call(base+'sort','error',dst='bad.xlsx',column='B',order='asc',**params)

    def test_word(self):
        from docx import Document
        doc = Document()
        doc.add_paragraph('标题')
        doc.save(self.root/'a.docx')
        base = 'office.doc.docx.'
        self.call(base+'heading',src='a.docx',dst='b.docx',index=1,level=2)
        self.call(base+'paragraph',src='b.docx',dst='c.docx',index=1,align='center')
        self.call(base+'font',src='c.docx',dst='d.docx',index=1,font='黑体',size=20)
        p = Document(self.root/'d.docx').paragraphs[0]
        self.assertEqual((p.style.style_id,p.alignment,p.runs[0].font.size.pt),('Heading2',1,20))
        self.call(base+'heading','error',src='a.docx',dst='b.docx',index=1,level=1)

    def test_ppt(self):
        from pptx import Presentation
        from PIL import Image
        Image.new('RGB',(50,25),'blue').save(self.root/'p.png')
        deck = Presentation()
        deck.slides.add_slide(deck.slide_layouts[6])
        deck.save(self.root/'a.pptx')
        base = 'office.ppt.image.'
        self.call(base+'insert',slide=1,src='a.pptx',dst='b.pptx',image='p.png',x=5,y=5,mm=30)
        self.call(base+'move',slide=1,index=1,src='b.pptx',dst='c.pptx',x=20,y=20)
        self.call(base+'resize',slide=1,index=1,src='c.pptx',dst='d.pptx',mm=50)
        self.call(base+'align',slide=1,index=1,src='d.pptx',dst='e.pptx',align='right')
        shape = Presentation(self.root/'e.pptx').slides[0].shapes[0]
        self.assertEqual((shape.top.mm,shape.width.mm,shape.height.mm),(20,50,25))
        self.assertEqual(shape.left+shape.width,deck.slide_width)
        self.call(base+'move','error',slide=1,index=1,src='b.pptx',dst='bad.pptx',x=900,y=20)
