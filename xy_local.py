"""One local action in a caller-selected single-writer directory."""
import json
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from xianyin_cli import apply_one, local, observe, reject_link


def strings(value):
    items = json.loads(value)
    if not isinstance(items, list) or not items or not all(isinstance(x,str) for x in items):
        raise ValueError('需要非空 JSON 字符串数组')
    return items


def check_report(path, report):
    with ZipFile(path) as z:
        if z.testzip():
            raise ValueError('ODS CRC')
        sheets = ET.fromstring(z.read('content.xml')).findall('.//{*}table')
    summary, details = [sheet.findall('{*}table-row') for sheet in sheets]
    count, amount = [Decimal(next(v for k,v in cell.attrib.items() if k.endswith('}value')))
                     for cell in summary[-1][1:]]
    return (count == report.matched_rows == len(details)-1 and amount == report.total
            and report.groups == len(summary)-2)


def document(key, src, dst, args):
    fmt = {'ppt':'.pptx','sheet':'.ods','doc':'.odt'}[key.split('.')[1]]
    if src.suffix.lower() != fmt or (dst and dst.suffix.lower() != fmt):
        raise ValueError('需要 ' + fmt)
    if fmt == '.pptx':
        from desktop.slides import read_slides, replace_text
        pages = read_slides(src)
        if not dst:
            return pages
        old, new = args['old'], args['new']
        hits = [i for i,row in enumerate(pages) if old in row]
        if len(hits) != 1:
            raise ValueError('需要唯一匹配页')
        i = hits[0]
        replace_text(src, dst, i, old, new)
        pages[i][pages[i].index(old)] = new
        return read_slides(dst) == pages
    from desktop.office import read_document, replace_once
    if not dst:
        return vars(read_document(src))
    replace_once(src, dst, args['old'], args['new'])
    read_document(dst)  # replace_once also checks the exact postcondition before save.
    return True


def execute(key, options):
    if key=='office.session':
        from office_session import start
        return start(**options)
    if '.native.' in key:
        from desktop.office_native import execute as native
        return native(key, options)
    args = dict(options)
    leaf = key.split('.')[-1]
    if key.startswith('assistant.chrome.'):
        if leaf=='talk':
            from xy_web_voice import talk
            return talk(args.get('window'),args.get('fast','off'))
        if leaf in ('visit','search','links','follow','find','controls','fill','choose','toggle','radio'):
            from xy_chrome_web import execute as web_action
            return web_action(leaf,args)
        if leaf not in ('open','voice'):
            from xy_tabs import execute as tab_action
            return tab_action(leaf,args)
        from xy_chrome import open_mail, voice
        return open_mail(args['target']) if leaf=='open' else voice(args.get('window'))
    if key.startswith('assistant.calc.'):
        from local_calc import calculate
        return calculate({'date':'日期','interval':'间隔','compare':'比价'}[leaf]+' '+args['text'])
    if key == 'assistant.apps.coverage':
        from xy_apps import coverage
        return dict(status='ok', data=coverage(args.get('app')))
    root = Path(args.pop('root'))
    reject_link(root)
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError('需要隔离目录')
    if key in ('file.find','file.batch','file.undo','file.rename'):
        from xy_files import manage
        return manage(root, leaf, args)
    src = local(root, args.pop('src')) if 'src' in args else None
    dst = local(root, args.pop('dst')) if 'dst' in args else None
    if dst and dst.exists():
        raise FileExistsError(dst.name)
    if key.startswith(('office.ppt.layout.', 'office.sheet.xlsx.', 'office.doc.docx.')) and leaf in ('inspect','range'):
        from xy_layout import inspect
        return dict(status='ok', data=inspect(key,src,args))
    if key == 'office.sheet.xlsx.read':
        from xy_office import read_cell
        return dict(status='ok', data=read_cell(src,args))
    if not dst:
        return dict(status='ok', data=read(key, root, src))
    try:
        ok, details = write(key, root, src, dst, args)
    except Exception as exc:
        if not dst.exists():
            raise
        return dict(status='unverified', dst=options['dst'], error=type(exc).__name__,
                    detail='已出现目标文件，请核对，勿重复执行。'+str(exc)[:200])
    return dict(status='verified' if ok else 'unverified', dst=options['dst'], **details)


def read(key, root, src):
    if key == 'file.inspect':
        return observe(root)
    if key.startswith('office.'):
        return document(key, src, None, {})
    if key == 'media.shotcut.inspect':
        from desktop.shotcut import inspect_timeline
        return inspect_timeline(src)
    from desktop import file_tools
    return {'file.zip.inspect':file_tools.inspect_zip, 'file.notes':file_tools.notes,
            'media.inspect':file_tools.media}[key](src)


def write(key, root, src, dst, args):
    if key in ('office.sheet.xlsx.chart','office.sheet.xlsx.pivot','office.sheet.xlsx.copy-range',
               'office.ppt.layout.textbox','office.ppt.layout.notes','office.doc.docx.table',
               'office.doc.docx.list-items'):
        from xy_objects import change
        return change(key,src,dst,args), {}
    if (key.startswith('office.ppt.layout.') or
        key in ('office.sheet.xlsx.fill','office.sheet.xlsx.formula','office.sheet.xlsx.style',
                'office.doc.docx.spacing','office.doc.docx.style')):
        from xy_layout import change
        return change(key,src,dst,args)
    if key.startswith(('office.sheet.xlsx.', 'office.doc.docx.', 'office.ppt.image.')):
        from xy_office import change
        return change(key,root,src,dst,args), {}
    if key == 'media.image.resize':
        from xy_apps import resize
        return resize(src, dst, int(args['width']))
    if key == 'file.mail.backup':
        from xy_apps import backup
        return backup(root, strings(args['files']), dst)
    if key.startswith('file.settings.'):
        from xy_apps import settings
        return settings(key.split('.')[-1], src, dst, args['field'], args['value'])
    leaf = key.split('.')[-1]
    if key.startswith('office.ppt.edit.'):
        from desktop.presentation import edit_copy, fields
        from pptx import Presentation
        edit = dict(target=leaf.replace('-','_'), **args)
        if 'values' in edit:
            edit['values'] = strings(edit['values'])
        edit_copy(src, dst, [edit])
        _, frames = fields(Presentation(str(dst)), edit)
        expected = edit['values'] if 'values' in edit else [edit['text']]
        return [f.text for f in frames] == expected, {}
    if key == 'office.sheet.report.from-csv':
        from desktop.workbook import csv_report
        report = csv_report(src, dst, **args)
        return check_report(dst, report), dict(rows=report.matched_rows,groups=report.groups,total=str(report.total))
    if key.startswith('office.export.'):
        if dst.suffix.lower() != '.'+leaf:
            raise ValueError('导出扩展名与命令不符')
        from desktop.direct import convert
        return convert(src, dst), {}
    if leaf == 'replace':
        return document(key, src, dst, args), {}
    if key == 'media.shotcut.build':
        from desktop.shotcut import build_project, inspect_timeline
        items = json.loads(args['clips'])
        if not isinstance(items,list) or not items or any(not isinstance(i,list) or len(i)!=3 for i in items):
            raise ValueError('clips 格式')
        clips = [(local(root,n),a,b) for n,a,b in items]
        build_project(dst, clips)
        timeline = inspect_timeline(dst)
        from desktop.shotcut import _number
        expected = [(path.resolve(),_number(a,25),_number(b,25)) for path,a,b in clips]
        actual = [(Path(t['source']).resolve(),t['start_frame'],t['end_frame']) for t in timeline]
        return expected == actual, dict(timeline=timeline)
    if key == 'file.zip.pack':
        from desktop.file_tools import pack
        return True, dict(summary=pack([local(root,n) for n in strings(args['files'])], dst))
    action = dict(op=leaf.replace('-','_'), dst=dst.relative_to(root).as_posix(), **args)
    if src:
        action['src'] = src.relative_to(root).as_posix()
        identity = src.stat().st_ino
    apply_one(root, action)
    if leaf == 'move':
        return not src.exists() and dst.stat().st_ino == identity, {}
    if leaf == 'copy':
        return src.read_bytes() == dst.read_bytes(), {}
    if leaf == 'write-text':
        return dst.read_bytes() == args['text'].encode(), {}
    return dst.is_dir(), {}
