"""Create office objects in trusted copies, validating before publication."""
from io import BytesIO
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

from xy_layout import area, load
from xy_office import cell, pick, source


def pivot(src, book, rows, a):
    headers = [c.value for c in rows[0]]
    if (len(rows)<2 or not all(isinstance(h,str) and h.strip() for h in headers)
            or len(set(h.casefold() for h in headers))!=len(headers)
            or a['name'].casefold() in (n.casefold() for n in book.sheetnames)
            or not a['name'].strip() or len(a['name'])>31 or book._external_links):
        raise ValueError('需要唯一文本表头、数据行和新表名')
    key,value = headers.index(a['group_by']),headers.index(a['amount'])
    totals = {}
    for row in rows[1:]:
        label,n = row[key].value,row[value].value
        if not isinstance(label,str) or not label.strip() or type(n) not in (float,int):
            raise ValueError('分组需为文本，金额需为数值常量')
        totals[label] = totals.get(label,0)+n
    exe = Path(os.environ.get('ProgramFiles','C:/Program Files'))/'LibreOffice/program/python.exe'
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        (root/'source.xlsx').write_bytes(src.read_bytes())
        run = subprocess.run([str(exe),'-B',str(Path(__file__).with_name('xy_pivot.py')),str(root)],
                             input=json.dumps(a).encode(),capture_output=True,timeout=75,
                             creationflags=subprocess.CREATE_NO_WINDOW)
        if run.returncode:
            raise ValueError('LibreOffice pivot: '+run.stderr.decode(errors='replace')[-240:])
        data = (root/'result.xlsx').read_bytes()
    from openpyxl import load_workbook
    result = load_workbook(BytesIO(data))
    ws = result[a['name']]
    observed = {r[0]:r[1] for r in ws.iter_rows(max_col=2,values_only=True) if r[0] in totals}
    if (result.sheetnames!=book.sheetnames+[a['name']] or len(ws._pivots)!=1
            or not all(k in observed and math.isclose(v,observed[k],rel_tol=1e-12,abs_tol=1e-9)
                       for k,v in totals.items())
            or any(result[a['sheet']][c.coordinate].value!=c.value for row in rows for c in row)):
        raise ValueError('透视表或原数据回读不一致')
    return data


def sheet(book,rows,op,a):
    if op=='copy-range':
        dest = book[a['target']]
        start = cell(dest,a['cell'])
        pairs = []
        for i,row in enumerate(rows):
            for j,c in enumerate(row):
                target = dest.cell(start.row+i,start.column+j)
                if (target.column>16384 or target.value is not None or c.data_type in ('f','e')
                        or (isinstance(c.value,str) and c.value.startswith('='))):
                    raise ValueError('仅支持常量复制到空白区域')
                pairs.append((target,c.value))
        for target,v in pairs:
            target.value = v
        return lambda d: all(d[dest.title][c.coordinate].value==v for c,v in pairs)
    from openpyxl.chart import LineChart, BarChart, Reference
    if len(rows)<2 or len(rows[0])<2 or any(type(c.value) not in (int,float)
            for row in rows[1:] for c in row[1:]):
        raise ValueError('需要首行标题、首列分类及数值列')
    if any(c.value is None for c in rows[0]) or any(r[0].value is None for r in rows[1:]):
        raise ValueError('标题与分类不能为空')
    ws = book[a['sheet']]
    anchor = cell(ws,a['cell'])
    chart = {'line':LineChart,'column':BarChart}[a['kind']]()
    chart.title = a['text']
    first,last = rows[0][0],rows[-1][-1]
    chart.add_data(Reference(ws,min_row=first.row,max_row=last.row,min_col=first.column+1,
                             max_col=last.column),titles_from_data=True)
    chart.set_categories(Reference(ws,min_row=first.row+1,max_row=last.row,min_col=first.column))
    ws.add_chart(chart,anchor.coordinate)
    def check(d):
        charts = d[ws.title]._charts
        actual = charts[-1]
        pos = actual.anchor._from
        return (len(charts)==len(ws._charts) and type(actual)==type(chart)
                and (pos.row+1,pos.col+1)==(anchor.row,anchor.column)
                and actual.title.tx.rich.p[0].r[0].t==a['text']
                and [s.cat.numRef.f for s in actual.series]==[s.cat.numRef.f for s in chart.series]
                and [s.val.numRef.f for s in actual.series]==[s.val.numRef.f for s in chart.series])
    return check


def slides(doc,op,a):
    from pptx.util import Mm
    def page(d):
        return pick(d.slides,a['slide'])
    if op=='notes':
        frame = page(doc).notes_slide.notes_text_frame
        expected = (frame.text+'\n' if frame.text else '')+a['text']
        if frame.text:
            frame.add_paragraph().text = a['text']
        else:
            frame.text = a['text']
        return lambda d:page(d).notes_slide.notes_text_frame.text==expected
    x,y,w,h = (Mm(float(a[k])) for k in ('x','y','mm','height'))
    if min(x,y)<0 or min(w,h)<=0 or x+w>doc.slide_width or y+h>doc.slide_height:
        raise ValueError('文本框越界')
    page(doc).shapes.add_textbox(x,y,w,h).text = a['text']
    def check(d):
        box = page(d).shapes[-1]
        return (box.left,box.top,box.width,box.height,box.text)==(x,y,w,h,a['text'])
    return check


def word(doc,op,a):
    def texts(row):
        return isinstance(row,list) and row and all(isinstance(v,str) for v in row)
    if op=='table':
        rows = json.loads(a['matrix'])
        if (not isinstance(rows,list) or not rows or not all(texts(r) for r in rows)
                or len({len(r) for r in rows})!=1 or len(rows)*len(rows[0])>2000):
            raise ValueError('需要矩形文本数组')
        table = doc.add_table(rows=len(rows),cols=len(rows[0]))
        for row,values in zip(table.rows,rows):
            for c,v in zip(row.cells,values):
                c.text = v
        return lambda d:[[c.text for c in r.cells] for r in d.tables[-1].rows]==rows
    items = json.loads(a['values'])
    if not texts(items) or len(items)>500:
        raise ValueError('需要 1–500 项文本')
    style = {'number':'List Number','bullet':'List Bullet'}[a['kind']]
    for text in items:
        doc.add_paragraph(text,style)
    return lambda d:[(p.text,p.style.name) for p in d.paragraphs[-len(items):]]==[(v,style) for v in items]


def change(key,src,dst,a):
    _,kind,_,op = key.split('.')
    reader,ext = load(kind)
    if dst.suffix.lower()!=ext:
        raise ValueError('目标格式不符')
    doc = reader(source(src,ext))
    if kind=='sheet':
        rows = area(doc[a['sheet']],a['area'])
    if op=='pivot':
        data = pivot(src,doc,rows,a)
    else:
        if kind=='sheet':
            check = sheet(doc,rows,op,a)
        else:
            check = (slides if kind=='ppt' else word)(doc,op,a)
        out = BytesIO()
        doc.save(out)
        data = out.getvalue()
        if not check(reader(BytesIO(data))):
            raise ValueError('对象重开核验失败')
    with dst.open('xb') as out:
        out.write(data)
    return dst.read_bytes()==data
