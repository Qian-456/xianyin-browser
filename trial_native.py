"""Local synthetic files for all three suites. No model, user data or benchmark inputs."""
import json
from pathlib import Path
import tempfile
import time
import sys
from datetime import datetime
from hashlib import sha256

from xy import request


def fixture(root):
    import xlsxwriter
    from pptx import Presentation
    from pptx.util import Pt
    with xlsxwriter.Workbook(str(root/'data.xlsx')) as book:
        book.set_properties({'created': datetime(2026,1,1)})
        ws = book.add_worksheet('Sales')
        for row, values in enumerate([['Region','Amount'],['East',12],['West',31],['North',18]]):
            ws.write_row(row,0,values)
        ws.write('F1','KEEP')
        book.add_worksheet('Other').write('A1','KEEP')
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    box = slide.shapes.add_textbox(Pt(40),Pt(40),Pt(400),Pt(55))
    box.name,box.text='Headline','Quarterly'
    table = slide.shapes.add_table(2,2,Pt(40),Pt(150),Pt(350),Pt(90))
    table.name='Metrics'
    table.table.cell(0,0).text='Region'
    table.table.cell(1,1).text='12'
    slide.notes_slide.notes_text_frame.text='Private draft'
    other = deck.slides.add_slide(deck.slide_layouts[6])
    other.shapes.add_textbox(Pt(30),Pt(30),Pt(300),Pt(40)).text='KEEP'
    deck.save(str(root/'deck.pptx'))


STYLE = dict(size=18,bold='yes',align='center')
CASES = {
    'sheet': [
        ('read',dict(range='A1:B4')),
        ('write',dict(range='A2:B3',values='[["华东",24],["华南",62]]')),
        ('formula',dict(range='B5',formula='=SUM(B2:B4)')),
        ('style',dict(range='A1:B1',**STYLE)),
        ('format',dict(range='B2:B4',format='0.00%')),
        ('sort',dict(range='A2:B4',column=2,order='desc')),
        ('clear',dict(range='A4:B4')),
        ('rename',dict(name='地区销售')),
    ],
    'ppt': [
        ('read',{}), ('text',dict(shape='Headline',text='季度销售')),
        ('style',dict(shape='Headline',**STYLE)),
        ('table-cell',dict(shape='Metrics',row=2,column=2,text='42')),
        ('move',dict(shape='Headline',x=90,y=65)),
        ('notes',dict(text='会议备注')),
        ('add-slide',dict(text='下一步计划')),
    ]
}

def run_case(root,backend,family,op,params,visible=False):
    from desktop.office_native import sheet_data
    from pptx import Presentation
    src = root/('data.xlsx' if family=='sheet' else 'deck.pptx')
    dst = root/(backend+'-'+op+src.suffix)
    args = ['office',family,'native',op,'--backend',backend,'--root',str(root),'--src',src.name]
    if op!='read':
        args += ['--dst',dst.name]
    if visible:
        args += ['--visible','yes']
    for k,v in params.items():
        args.extend(['--'+k,str(v)])
    before = sha256(src.read_bytes()).hexdigest()
    start = time.perf_counter()
    res = request(args)
    ms = round((time.perf_counter()-start)*1000)
    assert before==sha256(src.read_bytes()).hexdigest()
    ok = res['status'] in ('ok','verified')
    if ok and op=='read':
        if family=='sheet':
            ok = res['data']==[['Region','Amount'],['East',12],['West',31],['North',18]]
        else:
            ok = any(r['name']=='Headline' and r['text']=='Quarterly' for r in res['data'])
    if ok and dst.exists():
        if family=='sheet':
            ok = sheet_data(dst,dict(sheet=2))[1][1,1][0]=='KEEP' and sheet_data(dst,dict(sheet=1))[1][1,6][0]=='KEEP'
        else:
            ok = any(s.has_text_frame and s.text=='KEEP' for s in Presentation(str(dst)).slides[1].shapes)
    row = dict(family=family,op=op,backend=backend,ms=ms,ok=ok,status=res['status'],
               window_shown=res.get('window_shown'),open_ms=res.get('open_ms'),edit_ms=res.get('edit_ms'),save_close_ms=res.get('save_close_ms'),
               version=res.get('version'),reason=res.get('reason',res.get('error')),
               detail=res.get('detail','')[:170],sha256=before)
    return row


def main():
    backends = ['microsoft','wps','libreoffice']
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root)
        index = 0
        for family,cases in CASES.items():
            for op,params in cases:
                for b in backends[index:]+backends[:index]:
                    filters = [x for x in sys.argv[1:] if x!='--visible']
                    if filters and not any(s in (b,op,b+'/'+op) for s in filters):
                        continue
                    row = run_case(root,b,family,op,params,visible='--visible' in sys.argv[1:])
                    row['end'] = datetime.now().astimezone().isoformat(timespec='seconds')
                    print(json.dumps(row),flush=True)
                index = (index+1)%3


if __name__=='__main__':
    main()
