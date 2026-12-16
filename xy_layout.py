"""Bounded edits to trusted OOXML copies. Every write requires a round trip."""
import json
import math
import os
import re
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

from xy_office import pick, source


def area(ws, name):
    from openpyxl.utils import range_boundaries
    if not re.fullmatch(r'[A-Za-z]{1,3}[1-9]\d{0,6}(:[A-Za-z]{1,3}[1-9]\d{0,6})?',name):
        raise ValueError('A1 or A1:B2 required')
    x,y,u,v = range_boundaries(name)
    if not (x<=u<=16384 and y<=v<=1048576 and (u-x+1)*(v-y+1)<=2000):
        raise ValueError('invalid or oversized range')
    return list(ws.iter_rows(min_row=y,max_row=v,min_col=x,max_col=u))


def load(kind):
    if kind=='sheet':
        from openpyxl import load_workbook
        return load_workbook,'.xlsx'
    if kind=='ppt':
        from pptx import Presentation
        return Presentation,'.pptx'
    from docx import Document
    return Document,'.docx'


def inspect(key,src,a):
    kind = key.split('.')[1]
    reader,ext = load(kind)
    doc = reader(source(src,ext))
    if kind=='sheet':
        if key.endswith('.inspect'):
            return [dict(sheet=s.title,area=s.calculate_dimension()) for s in doc.worksheets]
        return [[c.value for c in row] for row in area(doc[a['sheet']],a['area'])]
    if kind=='doc':
        return [dict(index=i,text=p.text[:160],style=p.style.name)
                for i,p in enumerate(doc.paragraphs[:200],1)]
    return [dict(shape=i,name=s.name,text=s.text[:160] if s.has_text_frame else '',
                 x=s.left.mm,y=s.top.mm) for i,s in enumerate(pick(doc.slides,a['slide']).shapes,1)]


def color(a):
    if not re.fullmatch('[0-9a-fA-F]{6}',a['color']):
        raise ValueError('RGB required')
    return a['color'].upper()


def style(runs,a,kind):
    if kind=='ppt':
        from pptx.util import Pt
        from pptx.dml.color import RGBColor
    else:
        from docx.shared import Pt, RGBColor
    settings = {}
    if 'size' in a:
        size = int(a['size'])
        if not 1<=size<=200:
            raise ValueError('size')
        settings['size'] = Pt(size)
    if 'bold' in a:
        settings['bold'] = {'yes':True,'no':False}[a['bold']]
    if 'color' in a:
        settings['color'] = color(a)
    if not settings or not runs:
        raise ValueError('need existing text and style options')
    for r in runs:
        for k,v in settings.items():
            if k=='color':
                r.font.color.rgb = RGBColor.from_string(v)
            else:
                setattr(r.font,k,v)
    def verify(items):
        return [r.text for r in runs]==[r.text for r in items] and all(
            (str(r.font.color.rgb)==v if k=='color' else getattr(r.font,k)==v)
            for r in items for k,v in settings.items())
    return verify


def layout(doc,kind,op,a):
    if kind=='doc':
        def para(d):
            return pick(d.paragraphs,a['index'])
        p = para(doc)
        if op=='spacing':
            n = float(a['spacing'])
            if not 0.5<=n<=5:
                raise ValueError('spacing')
            p.paragraph_format.line_spacing = n
            return lambda d: para(d).text==p.text and abs(para(d).paragraph_format.line_spacing-n)<0.005
        check = style(p.runs,a,kind)
        return lambda d: check(para(d).runs)
    def slide(d):
        return pick(d.slides,a['slide'])
    page = slide(doc)
    if op=='background':
        from pptx.dml.color import RGBColor
        value = color(a)
        fill = page.background.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor.from_string(value)
        return lambda d: str(slide(d).background.fill.fore_color.rgb)==value
    if op=='reorder':
        ids = doc.slides._sldIdLst
        item = pick(ids,a['slide'])
        pick(ids,a['index'])
        ids.remove(item)
        ids.insert(int(a['index'])-1,item)
        order = [s.slide_id for s in doc.slides]
        return lambda d: [s.slide_id for s in d.slides]==order
    def runs(d):
        shape = pick(slide(d).shapes,a['shape'])
        if not shape.has_text_frame:
            raise ValueError('text shape required')
        return [r for p in shape.text_frame.paragraphs for r in p.runs]
    check = style(runs(doc),a,kind)
    return lambda d: check(runs(d))


def recalc(data):
    exe = Path(os.environ.get('ProgramFiles','C:/Program Files'))/'LibreOffice/program/soffice.com'
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        (root/'out').mkdir()
        (root/'book.xlsx').write_bytes(data)
        subprocess.run([str(exe),'-env:UserInstallation='+(root/'profile').as_uri(),
                        '--headless','--norestore','--convert-to','xlsx','--outdir',str(root/'out'),
                        str(root/'book.xlsx')],timeout=60,check=True,capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        return (root/'out/book.xlsx').read_bytes()


def spreadsheet(doc,op,a):
    from openpyxl.styles import PatternFill
    from openpyxl.formula.translate import Translator
    ws = doc[a['sheet']]
    rows = area(ws,a['area'])
    cells = [c for row in rows for c in row]
    if op=='style':
        fill = PatternFill('solid',fgColor='FF'+color(a))
        for c in cells:
            c.fill = fill
        return lambda c:c.fill.patternType=='solid' and c.fill.fgColor.rgb=='FF'+color(a)
    if op=='fill':
        matrix = json.loads(a['matrix'])
        if not isinstance(matrix,list) or len(matrix)!=len(rows) or any(
                not isinstance(r,list) or len(r)!=len(rows[0]) for r in matrix):
            raise ValueError('matrix shape')
        for c,v in zip(cells,[v for row in matrix for v in row]):
            if not ((isinstance(v,str) and 0<len(v)<=32767 and not v.startswith('='))
                    or (type(v) in (int,float) and math.isfinite(v))):
                raise ValueError('plain text or finite number required')
            c.value = v
    else:
        f = a['formula'].upper()
        if len(f)>256 or not re.fullmatch(r'=(?:SUM|AVERAGE|COUNT|MIN|MAX|ROUND|ABS|\$?[A-Z]{1,3}\$?[1-9]\d{0,6}(?!\d)|[\d.:,+*/() -])+',f):
            raise ValueError('仅支持同表数值运算和常用聚合')
        if doc._external_links:
            raise ValueError('external links')
        translator = Translator(f,origin=cells[0].coordinate)
        for c in cells:
            c.value = translator.translate_formula(c.coordinate)
    expected = {c.coordinate:c.value for c in cells}
    return lambda c:c.value==expected[c.coordinate]


def change(key,src,dst,a):
    _,kind,_,op = key.split('.')
    reader,ext = load(kind)
    if dst.suffix.lower()!=ext:
        raise ValueError('目标格式不匹配')
    doc = reader(source(src,ext))
    check = spreadsheet(doc,op,a) if kind=='sheet' else layout(doc,kind,op,a)
    stream = BytesIO()
    doc.save(stream)
    data = stream.getvalue()
    result = {}
    if op=='formula':
        data = recalc(data)
        cached = reader(BytesIO(data),data_only=True)[a['sheet']]
        result['values'] = [[c.value for c in r] for r in area(cached,a['area'])]
        if any(type(v) not in (int,float) or not math.isfinite(v) for r in result['values'] for v in r):
            raise ValueError('未得到有效重算结果')
    after = reader(BytesIO(data))
    if kind=='sheet':
        ok = after.sheetnames==doc.sheetnames and all(
            check(c) for row in area(after[a['sheet']],a['area']) for c in row)
    else:
        ok = check(after)
    if not ok:
        raise ValueError('重开核对未通过')
    with dst.open('xb') as out:
        out.write(data)
    return dst.read_bytes()==data,result
