"""Bounded native Office operations. Isolate COM/UNO from the GUI and verify the saved package."""
import json
import math
import os
from pathlib import Path
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from xianyin_cli import local, reject_link


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def cell(value):
    match = re.fullmatch(r'([A-Z]{1,3})([1-9][0-9]{0,6})',value)
    require(match,'A1 reference required')
    col = 0
    for c in match[1]:
        col = col*26+ord(c)-64
    row = int(match[2])
    require(col<=16384 and row<=1048576,'invalid cell')
    return row,col


def rectangle(address):
    a,_,b = address.partition(':')
    r,c = cell(a)
    rr,cc = cell(b) if _ else (r,c)
    require(rr>=r and cc>=c and (rr-r+1)*(cc-c+1)<=10000,'invalid range')
    return r,c,rr,cc


def validate(family, op, p):
    index = 'slide' if family=='ppt' else 'sheet'
    p.setdefault(index,1)
    for k in ('slide','sheet','row','column','x','y','size'):
        if k in p:
            p[k] = int(p[k])
            require((0 if k in ('x','y') else 1)<=p[k]<=10000,k)
    if 'text' in p:
        require(0<len(p['text'])<=32000 and not re.search(r'[\x00-\x1f]',p['text']),'single line text')
    if 'shape' in p:
        require(bool(p['shape'].strip()),'shape')
    if op=='style':
        require(p['bold'] in ('yes','no') and p['align'] in ('left','center','right')
                and 6<=p['size']<=96,'style')
        p['bold'] = p['bold']=='yes'
    if family=='ppt':
        return
    if op=='rename':
        require(re.fullmatch(r"[\w -]{1,31}",p['name']) and p['name'].strip(),'sheet name')
        return
    p['range'] = p['range'].upper()
    r,c,rr,cc = rectangle(p['range'])
    if op=='write':
        rows = json.loads(p['values'])
        require(isinstance(rows,list) and len(rows)==rr-r+1,'row count')
        for row in rows:
            require(isinstance(row,list) and len(row)==cc-c+1,'column count')
            for v in row:
                require((type(v) in (int,float) and abs(v)<1e15) or
                        (type(v) is str and 0<len(v)<=32000 and not re.match(r'\s*[=+@-]',v)
                         and not re.search(r'[\x00-\x1f]',v)),'literal text or number required')
        p['values'] = rows
    if op=='formula':
        m = re.fullmatch(r'=(SUM|AVERAGE|MIN|MAX|COUNT)\(([A-Z0-9]+:[A-Z0-9]+)\)',p['formula'])
        require(m and r==rr and c==cc,'unsupported formula')
        a,b,d,e = rectangle(m[2])
        require(not (a<=r<=d and b<=c<=e),'circular reference')
    if op=='sort':
        require(p['order'] in ('asc','desc') and p['column']<=cc-c+1 and rr>r,'sort')
    if op=='format':
        require(p['format'] in ('0','0.00','0%','0.00%','#,##0.00'),'format')


def preflight(src):
    require(src.stat().st_size<=48*1024**2,'package too large')
    with ZipFile(src) as z:
        parts = z.infolist()
        require(len(parts)<=4000 and len(set(z.namelist()))==len(parts)
                and sum(i.file_size for i in parts)<=96*1024**2,'package limits')
        for item in parts:
            name = item.filename.lower()
            require(not item.flag_bits&1 and not any(s in name for s in
                ('vbaproject','macrosheets','_xmlsignatures','externallinks','embeddings/',
                 'activex/','connections.xml','querytables/')),'active or signed package')
            if name.endswith(('.xml','.rels')):
                raw = z.read(item)
                require(b'<!DOCTYPE' not in raw and b'macroEnabled' not in raw,'unsupported XML')
                if name.endswith('.rels'):
                    require(all(t.get('TargetMode')!='External' for t in ET.fromstring(raw)),
                            'external references not supported')


def sheet_data(path, p):
    with ZipFile(path) as z:
        tree = ET.fromstring(z.read('xl/workbook.xml'))
        tab = tree.findall('{*}sheets/{*}sheet')[p['sheet']-1]
        rid = next(v for k,v in tab.attrib.items() if k.endswith('}id'))
        link, = [x.get('Target') for x in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
                 if x.get('Id')==rid and x.get('Type').endswith('/worksheet')]
        xml = ET.fromstring(z.read(posixpath.normpath(posixpath.join('xl',link)).lstrip('/')))
        strings = []
        if 'xl/sharedStrings.xml' in z.namelist():
            strings = [''.join(t.text or '' for t in x.findall('.//{*}t'))
                       for x in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        cells = {}
        for node in xml.findall('.//{*}sheetData/{*}row/{*}c'):
            raw = node.findtext('{*}v')
            kind = node.get('t','n')
            if kind=='s':
                raw = strings[int(raw)]
            elif kind=='inlineStr':
                raw = ''.join(t.text or '' for t in node.findall('.//{*}t'))
            elif kind=='n' and raw:
                raw = float(raw)
            cells[cell(node.get('r'))] = (raw,node.findtext('{*}f'),int(node.get('s','0')))
        styles = ET.fromstring(z.read('xl/styles.xml'))
        return tab.get('name'),cells,styles


def area(cells, address):
    r,c,rr,cc = rectangle(address)
    return [[cells.get((i,j),(None,None,0))[0] for j in range(c,cc+1)] for i in range(r,rr+1)]


def numeric_pattern(code):
    # Locale qualifiers do not change the digits or percent multiplier.
    return re.sub(r'^\[\$-[0-9A-Fa-f]+\]', '', code or '')


def check_sheet(path, op, p, before):
    name,cells,styles = sheet_data(path,p)
    if op=='rename':
        return name==p['name']
    result = area(cells,p['range'])
    if op=='write':
        return result==p['values']
    r,c,rr,cc = rectangle(p['range'])
    if op=='formula':
        formula = p['formula'][1:]
        func,ref = formula[:-1].split('(')
        nums = [v for row in area(before,ref) for v in row if type(v) is float]
        expected = {'SUM':sum,'MIN':min,'MAX':max,'AVERAGE':lambda a:sum(a)/len(a),'COUNT':len}[func](nums)
        val,expr,_ = cells[r,c]
        return expr and expr.replace('$','').upper()==formula and math.isclose(val,expected,abs_tol=1e-9)
    if op=='sort':
        return result==sorted(area(before,p['range']),key=lambda row:row[p['column']-1],
                              reverse=p['order']=='desc')
    if op=='clear':
        return all(cells.get((i,j),(None,None))[:2]==(None,None)
                   for i in range(r,rr+1) for j in range(c,cc+1))
    if result!=area(before,p['range']):
        return False
    formats = {'1':'0','2':'0.00','4':'#,##0.00','9':'0%','10':'0.00%'}
    formats.update({x.get('numFmtId'):x.get('formatCode') for x in styles.findall('{*}numFmts/{*}numFmt')})
    for i in range(r,rr+1):
        for j in range(c,cc+1):
            xf = styles.find('{*}cellXfs')[cells[i,j][2]]
            if op=='format':
                if numeric_pattern(formats.get(xf.get('numFmtId')))!=p['format']:
                    return False
            else:
                font = styles.find('{*}fonts')[int(xf.get('fontId','0'))]
                b = font.find('{*}b')
                bold = b is not None and b.get('val','1') not in ('0','false')
                if (bold!=p['bold'] or float(font.find('{*}sz').get('val'))!=p['size']
                        or xf.find('{*}alignment').get('horizontal')!=p['align']):
                    return False
    return True


def inherited_size(shape, paragraph, page, deck):
    # Plain text boxes can inherit the master size; placeholders have other rules.
    if shape.is_placeholder:
        return None
    from pptx.util import Pt
    tag = '{*}lvl%dpPr/{*}defRPr' % (paragraph.level+1)
    for parent, prefix in [(shape._element, '{*}txBody/{*}lstStyle/'),
                           (page.slide_layout.slide_master._element,'{*}txStyles/{*}otherStyle/'),
                           (deck._element,'{*}defaultTextStyle/')]:
        prop = parent.find(prefix + tag)
        if prop is not None and prop.get('sz'):
            return Pt(int(prop.get('sz'))/100)
    return None


def check_ppt(path, op, p, count):
    from pptx import Presentation
    from pptx.enum.text import PP_ALIGN
    deck = Presentation(str(path))
    slides = deck.slides
    if op=='add-slide':
        return len(slides)==count+1 and any(s.has_text_frame and s.text==p['text'] for s in slides[-1].shapes)
    if len(slides)!=count:
        return False
    page = slides[p['slide']-1]
    if op=='notes':
        return page.has_notes_slide and page.notes_slide.notes_text_frame.text==p['text']
    shape, = [s for s in page.shapes if s.name==p['shape']]
    if op=='table-cell':
        return shape.table.cell(p['row']-1,p['column']-1).text==p['text']
    if op=='move':
        return abs(shape.left.pt-p['x'])<1 and abs(shape.top.pt-p['y'])<1
    if op=='text':
        return shape.text==p['text']
    paragraphs = shape.text_frame.paragraphs
    for paragraph in paragraphs:
        if not paragraph.text:
            continue
        if paragraph.alignment!=getattr(PP_ALIGN,p['align'].upper()):
            return False
        for run in paragraph.runs:
            size = run.font.size or paragraph.font.size or inherited_size(shape,paragraph,page,deck)
            bold = run.font.bold if run.font.bold is not None else paragraph.font.bold
            if not size or abs(size.pt-p['size'])>.1 or bool(bold)!=p['bold']:
                return False
    return bool(shape.text)


def execute(key, options):
    p = dict(options)
    _,family,_,op = key.split('.')
    visible = p.pop('visible','no')
    require(visible in ('yes','no'),'visible must be yes or no')
    backend = p.pop('backend')
    require(backend in ('microsoft','wps','libreoffice'),'unknown backend')
    root = Path(p.pop('root'))
    reject_link(root)
    root = root.resolve(strict=True)
    src = local(root,p.pop('src'))
    dst = local(root,p.pop('dst')) if op!='read' else None
    ext = '.xlsx' if family=='sheet' else '.pptx'
    require(src.suffix.lower()==ext and src.is_file(),ext)
    if dst:
        require(dst.suffix.lower()==ext and not dst.exists() and dst.parent.is_dir(),'new destination required')
    validate(family,op,p)
    preflight(src)
    result = dict(backend=backend,status='blocked')
    program = Path(os.environ.get('ProgramFiles','C:/Program Files'))/'LibreOffice/program'
    exe = program/'python.exe' if backend=='libreoffice' else sys.executable
    if not Path(exe).is_file():
        return dict(result,reason='missing interpreter')
    if family=='sheet':
        _,before,_ = sheet_data(src,p)
    else:
        from pptx import Presentation
        before = len(Presentation(str(src)).slides)
    with tempfile.TemporaryDirectory(prefix='xy-native-',ignore_cleanup_errors=True) as tmp:
        path = Path(tmp).resolve()/(('XY'+uuid.uuid4().hex[:12] if visible=='yes' else 'sample')+ext)
        shutil.copyfile(src,path)
        job = dict(backend=backend,visible=visible=='yes',path=str(path),family=family,op=op,options=p)
        try:
            worker = subprocess.run([exe,'-B',str(Path(__file__).with_name('office_worker.py'))],
                input=json.dumps(job).encode(),capture_output=True,timeout=45,
                env=dict(os.environ,XY_LO_PROGRAM=str(program)),creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired:
            return dict(result,reason='timeout')
        if worker.returncode or not worker.stdout.strip():
            return dict(result,reason='worker unavailable')
        reply = json.loads(worker.stdout.strip().splitlines()[-1])
        if 'error' in reply:
            return dict(result,reason=reply['error'],detail=reply['detail'])
        result.update(reply)
        if not dst:
            return dict(result,status='ok')
        try:
            valid = (check_sheet if family=='sheet' else check_ppt)(path,op,p,before)
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
            return dict(result,status='unverified',reason=type(exc).__name__)
        if not valid:
            return dict(result,status='unverified',reason='readback mismatch')
        # Same-directory staging prevents incomplete delivery on write failure.
        with tempfile.TemporaryDirectory(dir=dst.parent) as stage:
            output = Path(stage)/dst.name
            shutil.copyfile(path,output)
            os.link(output,dst)
        return dict(result,status='verified',dst=dst.relative_to(root).as_posix())
