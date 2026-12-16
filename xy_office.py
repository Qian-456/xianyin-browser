"""Small trusted OOXML files. Save only a checked new copy."""
import re
from io import BytesIO
from zipfile import ZipFile
from xianyin_cli import local


def source(path, ext):
    if path.suffix.lower() != ext or path.stat().st_size > 32*1024**2:
        raise ValueError('需要 32 MB 内的 '+ext)
    with ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > 96*1024**2:
            raise ValueError('文档解压后过大')
    return BytesIO(path.read_bytes())


def cell(ws, name):
    if not re.fullmatch('[A-Za-z]{1,3}[1-9][0-9]{0,6}', name):
        raise ValueError('A1 address required')
    target = ws[name]
    if target.column > 16384:
        raise ValueError(name)
    return target


def read_cell(src, a):
    from openpyxl import load_workbook
    return cell(load_workbook(source(src,'.xlsx'))[a['sheet']],a['cell']).value


def sheet(book, op, a):
    from openpyxl.utils import column_index_from_string
    name = a['sheet']
    ws = book[name]
    if op == 'freeze':
        if ws.freeze_panes:
            raise ValueError('已有冻结窗格，请先核对')
        ws.freeze_panes = 'A2'
        return lambda b: b[name].freeze_panes == 'A2'
    if op == 'write':
        target = cell(ws, a['cell'])
        v = a['value']
        if not v or len(v)>32767 or v.startswith('='):
            raise ValueError('仅支持非空文字或数字')
        if re.fullmatch(r'-?(?:0|[1-9]\d*)(?:\.\d+)?',v) and len(v)<=15:
            v = float(v) if '.' in v else int(v)
        target.value = v
        return lambda b: b[name][target.coordinate].value == v
    col = column_index_from_string(a['column'])
    if (not 1 <= col <= ws.max_column or ws.max_row < 2 or ws.max_row*ws.max_column > 100000
            or ws.merged_cells or ws.tables or ws.auto_filter.ref or ws.row_dimensions):
        raise ValueError('需要有表头的简单数据表，无合并、表对象、行设置或已有筛选')
    rows = list(ws.iter_rows(min_row=2))
    if any(c.data_type in ('f','e') or c.hyperlink or c.comment
           or (isinstance(c.value,str) and c.value.startswith('=')) for r in rows for c in r):
        raise ValueError('不支持公式、错误、超链接或批注')
    if op == 'filter':
        hidden = [str(r[col-1].value) != a['value'] for r in rows]
        if all(hidden):
            raise ValueError('没有匹配行')
        for i,flag in enumerate(hidden,2):
            ws.row_dimensions[i].hidden = flag
        return lambda b: [b[name].row_dimensions[i].hidden for i in range(2,len(rows)+2)] == hidden
    if any(c.has_style for r in rows for c in r):
        raise ValueError('排序只接受无样式数据行')
    values = [tuple(c.value for c in row) for row in rows]
    values.sort(key=lambda row:row[col-1],reverse={'asc':False,'desc':True}[a['order']])
    for row, data in zip(rows,values):
        for c,v in zip(row,data):
            c.value = v
    return lambda b: list(b[name].iter_rows(min_row=2,values_only=True)) == values


def pick(items, index):
    i = int(index)
    if not 1 <= i <= len(items):
        raise ValueError('序号越界')
    return items[i-1]


def paragraph(doc, op, a):
    from docx.shared import Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH as Align
    from docx.oxml.ns import qn
    def target(d):
        return pick(d.paragraphs,a['index'])
    p = target(doc)
    text = p.text
    if op == 'heading':
        p.style = 'Heading '+str(pick(range(1,10),a['level']))
        check = lambda q:q.style.style_id == p.style.style_id
    elif op == 'paragraph':
        p.alignment = dict(left=Align.LEFT, center=Align.CENTER, right=Align.RIGHT)[a['align']]
        check = lambda q:q.alignment == p.alignment
    else:
        size = int(a['size'])
        if not 1 <= size <= 200 or not p.runs or not a['font'].strip():
            raise ValueError('需要正文、字体名及有效字号')
        for r in p.runs:
            r.font.name = a['font']
            r.font.size = Pt(size)
            r._element.rPr.rFonts.set(qn('w:eastAsia'),a['font'])
        def check(q):
            return len(q.runs)==len(p.runs) and all(
                r.font.name==a['font'] and r.font.size==Pt(size)
                and r._element.rPr.rFonts.get(qn('w:eastAsia'))==a['font'] for r in q.runs)
    return lambda d: target(d).text == text and check(target(d))


def picture(doc, op, a, root):
    from pptx.util import Mm
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    def pictures(d):
        return [s for s in pick(d.slides,a['slide']).shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
    def mm(k):
        return Mm(float(a[k]))
    if op == 'insert':
        path = local(root,a['image'])
        if path.suffix.lower() not in ('.jpg','.png','.jpeg') or path.stat().st_size > 16*1024**2:
            raise ValueError('需要 PNG 或 JPEG')
        s = pick(doc.slides,a['slide']).shapes.add_picture(str(path),mm('x'),mm('y'),width=mm('mm'))
        index = len(pictures(doc))
    else:
        index = a['index']
        s = pick(pictures(doc),index)
        if op == 'move':
            s.left,s.top = mm('x'),mm('y')
        elif op == 'resize':
            s.height = round(s.height*mm('mm')/s.width)
            s.width = mm('mm')
        else:
            gap = doc.slide_width-s.width
            s.left = dict(left=0,center=gap//2,right=gap)[a['align']]
    if (min(s.left,s.top)<0 or min(s.width,s.height)<=0 or s.left+s.width>doc.slide_width
            or s.top+s.height>doc.slide_height):
        raise ValueError('图片超出幻灯片')
    def props(shape):
        return shape.left,shape.top,shape.width,shape.height,shape.image.sha1
    return lambda d: props(pick(pictures(d),index))==props(s)


def change(key,root,src,dst,args):
    _,_,fmt,op = key.split('.')
    if fmt == 'xlsx':
        from openpyxl import load_workbook as load
        edit = sheet
    elif fmt == 'docx':
        from docx import Document as load
        edit = paragraph
    else:
        from pptx import Presentation as load
        fmt = 'pptx'
        edit = lambda d,o,a:picture(d,o,a,root)
    if dst.suffix.lower() != '.'+fmt:
        raise ValueError('目标扩展名不符')
    doc = load(source(src,'.'+fmt))
    check = edit(doc,op,args)
    out = BytesIO()
    doc.save(out)
    if not check(load(BytesIO(out.getvalue()))):
        raise ValueError('副本核对失败')
    with dst.open('xb') as f:
        f.write(out.getvalue())
    return dst.read_bytes()==out.getvalue()
