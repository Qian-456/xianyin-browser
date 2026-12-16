"""Round-trip synthetic explicit text edits; no personal documents."""
from pathlib import Path
import tempfile
import unittest
import time
from xy import request


class QuickOffice(unittest.TestCase):
    def test_edits(self):
        from docx import Document
        from pptx import Presentation
        from openpyxl import Workbook,load_workbook
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            doc=Document()
            doc.add_paragraph('月报')
            doc.add_paragraph('进度')
            doc.save(root/'a.docx')
            book=Workbook()
            book.active.append(['日期','金额'])
            book.save(root/'a.xlsx')
            deck=Presentation()
            for title in '甲乙丙':
                deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text=title
            deck.save(root/'a.pptx')
            originals={p:p.read_bytes() for p in root.iterdir()}
            cases=[
                ('冻结首行','xlsx',lambda p:load_workbook(p).active.freeze_panes=='A2'),
                ('把第2段加粗','docx',lambda p:Document(p).paragraphs[1].runs[0].bold),
                ('把第1段居中','docx',lambda p:Document(p).paragraphs[0].alignment==1),
                ('把第1页移到第3页','pptx',lambda p:[s.shapes.title.text for s in Presentation(p).slides]==list('乙丙甲')),
                ('第2段双倍行距','docx',lambda p:Document(p).paragraphs[1].paragraph_format.line_spacing==2),
                ('把第1段设为一级标题','docx',lambda p:Document(p).paragraphs[0].style.style_id=='Heading1')]
            for i,(text,ext,verify) in enumerate(cases):
                self.assertEqual(request(['do',text])['status'],'blocked')
                out=root/f'out{i}.{ext}'
                args=['do',text,'--root',tmp,'--src','a.'+ext,'--dst',out.name]
                if ext=='xlsx':
                    args+=['--sheet','Sheet']
                start=time.perf_counter()
                result=request(args)
                print(ext,i,round((time.perf_counter()-start)*1000,2))
                self.assertEqual(result['status'],'verified',result)
                self.assertTrue(verify(out))
                before=out.read_bytes()
                self.assertEqual(request(args)['status'],'error')
                self.assertEqual(before,out.read_bytes())
            self.assertTrue(all(p.read_bytes()==raw for p,raw in originals.items()))
