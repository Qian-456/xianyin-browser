"""Change selected slide fields on a copy. Never launch Office or fetch external links."""
from copy import deepcopy
from io import BytesIO
from zipfile import BadZipFile, ZipFile

from pptx import Presentation
from pptx.exc import PythonPptxError
from pptx.oxml.ns import qn


def index(value, count):
    if type(value) is not int or not 1 <= value <= count:
        raise ValueError('invalid one-based index')
    return value - 1


def unique(items):
    if len(items) != 1:
        raise ValueError('ambiguous or absent field')
    return items[0]


def fields(deck, edit):
    slide = deck.slides[index(edit['slide'], len(deck.slides))]
    target = edit['target']
    if target == 'table_row':
        tables = [s.table for s in slide.shapes if s.has_table]
        table = tables[index(edit['table'], len(tables))] if 'table' in edit else unique(tables)
        cells = table.rows[index(edit['row'], len(table.rows))].cells
        if any(c.is_spanned or c.is_merge_origin for c in cells):
            raise ValueError('merged row')
        return slide, [c.text_frame for c in cells]
    roles = {'title': ('TITLE', 'CENTER_TITLE'), 'content': ('OBJECT', 'BODY')}
    shapes = [s for s in slide.shapes if s.has_text_frame and s.is_placeholder
              and s.placeholder_format.type.name in roles[target]]
    return slide, [unique(shapes).text_frame]


def change(frame, text, sample=None):
    if not isinstance(text, str) or len(text) > 4096 or any(ord(c) < 32 for c in text):
        raise ValueError('single line required')
    paragraph = unique(frame.paragraphs)
    if paragraph._p.find(qn('a:fld')) is not None or len(paragraph.runs) > 1:
        raise ValueError('complex paragraph')
    run = paragraph.runs[0] if paragraph.runs else paragraph.add_run()
    if sample is not None:
        original = unique(sample.paragraphs)
        if original.runs:
            style = original.runs[0]._r.find(qn('a:rPr'))
            if style is not None:
                new_style = deepcopy(style)
                for child in list(new_style):
                    if child.tag in (qn('a:hlinkClick'), qn('a:hlinkMouseOver')):
                        new_style.remove(child)
                old = run._r.find(qn('a:rPr'))
                if old is not None:
                    run._r.remove(old)
                run._r.insert(0, new_style)
    run.text = text


def render(src, edits):
    if not isinstance(edits, list) or not 1 <= len(edits) <= 32:
        raise ValueError('invalid edit list')
    with ZipFile(src) as archive:
        parts = archive.infolist()
        if (len(parts) > 4000 or len(set(archive.namelist())) != len(parts)
                or sum(p.file_size for p in parts) > 96 * 1024**2
                or any(p.flag_bits & 1 or 'vbaproject' in p.filename.lower()
                       or p.filename.startswith('_xmlsignatures/') for p in parts)):
            raise ValueError('unsupported package')
        deck = Presentation(str(src))
        changed = {}
        for edit in edits:
            slide, frames = fields(deck, edit)
            values = edit['values'] if edit['target'] == 'table_row' else [edit['text']]
            if not isinstance(values, list) or len(values) != len(frames):
                raise ValueError('wrong number of values')
            example = None
            if 'style_from' in edit:
                if edit['target'] != 'title':
                    raise ValueError('only title style supported')
                ref, samples = fields(deck, dict(slide=edit['style_from'], target='title'))
                example = samples[0]
                shape, source = slide.shapes.title, ref.shapes.title
                shape.left, shape.top = source.left, source.top
                shape.width, shape.height = source.width, source.height
            for frame, value in zip(frames, values):
                change(frame, value, example)
            changed[str(slide.part.partname).lstrip('/')] = slide.part.blob
        output = BytesIO()
        with ZipFile(output, 'w') as dest:
            for part in parts:
                data = changed.get(part.filename)
                if data is None:
                    data = archive.read(part)
                dest.writestr(deepcopy(part), data)
    output.seek(0)
    check = Presentation(output)
    for edit in edits:
        _, frames = fields(check, edit)
        expected = edit['values'] if edit['target'] == 'table_row' else [edit['text']]
        if [frame.text for frame in frames] != expected:
            raise ValueError('readback mismatch')
    return output.getvalue()


def edit_copy(src, dst, edits):
    if src.suffix.lower() != '.pptx' or dst.suffix.lower() != '.pptx' or src.stat().st_size > 48*1024**2:
        raise ValueError('expected small pptx')
    try:
        content = render(src, edits)
    except (BadZipFile, PythonPptxError, SyntaxError, IndexError, AttributeError) as exc:
        raise ValueError('invalid presentation') from exc
    with dst.open('xb') as stream:
        stream.write(content)
