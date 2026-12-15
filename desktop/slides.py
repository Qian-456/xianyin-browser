"""Small, self-contained OOXML fixtures for local WPS/PowerPoint format tests.

Only open documents in the exact schema emitted here. Do not use this as a
general-purpose PPTX editor or assume a WPS desktop workflow has run.
"""
import io
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

_BASE = 'http://schemas.openxmlformats.org'
_A = _BASE + '/drawingml/2006/main'
_R = _BASE + '/officeDocument/2006/relationships'
_P = _BASE + '/presentationml/2006/main'
_NS = f'xmlns:a="{_A}" xmlns:r="{_R}" xmlns:p="{_P}"'
_MIME = 'application/vnd.openxmlformats-officedocument.presentationml.'
_GROUP = (
    '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
    '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
    '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
)
_DEFAULT = [('项目周报', '准备中'), ('进度', '本周已完成素材整理')]
_MAX_SLIDES = 32


def _rels(*pairs):
    body = ''.join(f'<Relationship Id="rId{i}" Type="{_R}/{kind}" Target="{path}"/>'
                   for i, (kind, path) in enumerate(pairs, 1))
    return f'<Relationships xmlns="{_BASE}/package/2006/relationships">{body}</Relationships>'


def _theme():
    colors = '000000 FFFFFF 19304A F3F6FC 006B70 6346B8 386ABA 0F7B55 845621 9D4174 0071BC 865C9B'
    keys = 'dk1 lt1 dk2 lt2 accent1 accent2 accent3 accent4 accent5 accent6 hlink folHlink'
    palette = ''.join(f'<a:{key}><a:srgbClr val="{col}"/></a:{key}>'
                      for key, col in zip(keys.split(), colors.split()))
    faces = '<a:latin typeface="Calibri"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface="Arial"/>'
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    line = f'<a:ln w="12700">{fill}</a:ln>'
    effect = '<a:effectStyle><a:effectLst/></a:effectStyle>'
    return (f'<a:theme xmlns:a="{_A}" name="Xianyin"><a:themeElements>'
            f'<a:clrScheme name="Office">{palette}</a:clrScheme>'
            f'<a:fontScheme name="Office"><a:majorFont>{faces}</a:majorFont>'
            f'<a:minorFont>{faces}</a:minorFont></a:fontScheme>'
            f'<a:fmtScheme name="Office"><a:fillStyleLst>{fill*3}</a:fillStyleLst>'
            f'<a:lnStyleLst>{line*3}</a:lnStyleLst><a:effectStyleLst>{effect*3}</a:effectStyleLst>'
            f'<a:bgFillStyleLst>{fill*3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')


def _shape(i, text):
    if not isinstance(text, str) or not text.strip() or len(text) > 256 or not text.isprintable():
        raise ValueError('Expected one printable paragraph of 1–256 characters')
    y, size, color = (1100000, 3600, '19304A') if i == 2 else (2600000, 2400, '006B70')
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="Text {i}"/>'
            '<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="750000" y="{y}"/><a:ext cx="10692000" cy="1200000"/>'
            '</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="zh-CN" sz="{size}">'
            f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill></a:rPr>'
            f'<a:t>{escape(text)}</a:t></a:r></a:p></p:txBody></p:sp>')


def _parts(slides):
    if not 1 <= len(slides) <= _MAX_SLIDES:
        raise ValueError('Expected 1–32 slides')
    paths = [f'slides/slide{i+1}.xml' for i in range(len(slides))]
    parts = {
        '_rels/.rels': _rels(('officeDocument', 'ppt/presentation.xml')),
        'ppt/theme/theme1.xml': _theme(),
        'ppt/slideMasters/slideMaster1.xml': (
            f'<p:sldMaster {_NS}><p:cSld><p:spTree>{_GROUP}</p:spTree></p:cSld>'
            '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" '
            'accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" '
            'accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/>'
            '</p:sldLayoutIdLst></p:sldMaster>'),
        'ppt/slideMasters/_rels/slideMaster1.xml.rels': _rels(
            ('slideLayout', '../slideLayouts/slideLayout1.xml'), ('theme', '../theme/theme1.xml')),
        'ppt/slideLayouts/slideLayout1.xml': (
            f'<p:sldLayout {_NS} type="blank"><p:cSld name="Blank"><p:spTree>{_GROUP}'
            '</p:spTree></p:cSld></p:sldLayout>'),
        'ppt/slideLayouts/_rels/slideLayout1.xml.rels': _rels(
            ('slideMaster', '../slideMasters/slideMaster1.xml')),
        'ppt/_rels/presentation.xml.rels': _rels(('slideMaster', 'slideMasters/slideMaster1.xml'),
                                                *(('slide', p) for p in paths)),
    }
    ids = ''.join(f'<p:sldId id="{256+i}" r:id="rId{i+2}"/>' for i in range(len(slides)))
    parts['ppt/presentation.xml'] = (
        f'<p:presentation {_NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/>'
        f'</p:sldMasterIdLst><p:sldIdLst>{ids}</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/>'
        '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    types = {'presentation.xml': 'presentation.main', 'slideMasters/slideMaster1.xml': 'slideMaster',
             'slideLayouts/slideLayout1.xml': 'slideLayout'}
    for i, (path, pair) in enumerate(zip(paths, slides), 1):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError('Each slide must contain a title and body')
        parts['ppt/'+path] = (f'<p:sld {_NS}><p:cSld><p:spTree>{_GROUP}{_shape(2,pair[0])}'
                             f'{_shape(3,pair[1])}</p:spTree></p:cSld></p:sld>')
        parts[f'ppt/slides/_rels/slide{i}.xml.rels'] = _rels(
            ('slideLayout', '../slideLayouts/slideLayout1.xml'))
        types[path] = 'slide'
    entries = ''.join(f'<Override PartName="/ppt/{p}" ContentType="{_MIME}{k}+xml"/>' for p,k in types.items())
    parts['[Content_Types].xml'] = (
        f'<Types xmlns="{_BASE}/package/2006/content-types"><Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/ppt/theme/theme1.xml" '
        f'ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>{entries}</Types>')
    return {k: v.encode('utf-8') for k, v in parts.items()}


def _file(path):
    path = Path(path)
    if path.suffix.lower() != '.pptx':
        raise ValueError('Expected a .pptx file')
    return path


def create_demo(path, slides=None) -> Path:
    path = _file(path)
    data = io.BytesIO()
    with ZipFile(data, 'w', compression=ZIP_DEFLATED) as z:
        for name, content in _parts(_DEFAULT if slides is None else slides).items():
            z.writestr(name, content)
    with path.open('xb') as dest:
        dest.write(data.getvalue())
    return path


def read_slides(path) -> list[list[str]]:
    path = _file(path)
    if path.stat().st_size > 1024*1024:
        raise ValueError('Not a demo file')
    with ZipFile(path) as z:
        items = z.infolist()
        if (len(items) > 9+2*_MAX_SLIDES or len(items) != len(set(z.namelist()))
                or any(i.file_size > 16384 for i in items)):
            raise ValueError('Unexpected package size or duplicate parts')
        parts = {i.filename: z.read(i) for i in items}
    slides = []
    for i in range(1, _MAX_SLIDES+1):
        slide = parts.get(f'ppt/slides/slide{i}.xml')
        if slide is None:
            break
        if b'<!' in slide or not slide.startswith(b'<p:sld '):
            raise ValueError('Unexpected XML')
        slides.append([e.text for e in ET.fromstring(slide).iter(f'{{{_A}}}t')])
    if parts != _parts(slides):
        raise ValueError('Only unmodified demo structures are supported')
    return slides


def replace_text(src, dst, slide_index: int, old: str, new: str) -> Path:
    """Replace a unique whole paragraph on one zero-based slide, never overwrite."""
    slides = read_slides(src)
    if type(slide_index) is not int or not 0 <= slide_index < len(slides):
        raise ValueError('Invalid slide index')
    page = slides[slide_index]
    if page.count(old) != 1 or old == new:
        raise ValueError('Expected one unique target and a changed value')
    page[page.index(old)] = new
    return create_demo(dst, slides)
