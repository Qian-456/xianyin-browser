"""File-level operations only. No application launch or profile discovery."""
import json
import re
from zipfile import ZipFile

from xianyin_cli import local

SCENES = {
    'GIMP': ('media.image media.inspect', '图层、选区、XCF 工程'),
    'Thunderbird': ('file.mail file.zip', '邮箱同步、过滤规则、恢复到账号'),
    'VLC': ('file.settings.vlc media.inspect', '播放控制、重启后验证'),
    'VS Code': ('file.settings.vscode', 'JSONC、扩展、界面生效检查'),
    'Writer': ('office.doc.odt office.doc.docx office.export', '选区样式和版面检查'),
    'Calc': ('office.sheet office.export', '公式重算和单元格格式检查'),
    'Impress': ('office.ppt office.export', '复杂对象定位和渲染比对'),
    '系统': ('file.find file.rename file.batch file.undo file.inspect file.mkdir file.copy file.move file.write-text file.zip', '系统偏好设置'),
}


def coverage(app=None):
    from xy_catalog import COMMANDS, describe
    def normalize(s):
        return s.casefold().replace('libreoffice', '').replace('_', '').replace(' ', '')
    result = {}
    for name, (groups, gap) in SCENES.items():
        if app is not None and normalize(app) != normalize(name) and not (name == '系统' and app.lower() == 'os'):
            continue
        commands = {}
        for key, spec in COMMANDS.items():
            if any(key == group or key.startswith(group + '.') for group in groups.split()):
                commands[key] = dict(title=spec.title, status=describe(key, False)['status'])
        result[name] = dict(local=commands, gaps=gap)
    if not result:
        raise ValueError('可选应用 ' + ', '.join(SCENES))
    return result


def resize(src, dst, width):
    from PIL import Image, ImageOps
    if dst.suffix.lower() != '.png' or not 1 <= width <= 8192:
        raise ValueError('需要 PNG 目标和 1–8192 的宽度')
    with Image.open(src, formats=['PNG', 'JPEG']) as image:
        if image.width * image.height > 20000000 or image.is_animated:
            raise ValueError('限 2000 万像素内静态图片')
        upright = ImageOps.exif_transpose(image)
        height = max(1, round(width * upright.height / upright.width))
        if height > 8192 or width * height > 20000000:
            raise ValueError('目标过大')
        out = upright.convert('RGBA').resize((width, height), Image.Resampling.LANCZOS)
        out.info.clear()
        with dst.open('xb') as stream:
            out.save(stream, 'PNG')
        with Image.open(dst) as check:
            return check.size == out.size and check.tobytes() == out.tobytes(), dict(width=width, height=height)


def backup(root, names, dst):
    if len(names) > 300 or dst.suffix.lower() != '.zip':
        raise ValueError('最多 300 封，目标需为 ZIP')
    paths = [local(root, name) for name in names]
    entries = [p.relative_to(root).as_posix() for p in paths]
    if len(set(n.casefold() for n in entries)) != len(paths):
        raise ValueError('重复邮件路径')
    if any(p.suffix.lower() != '.eml' or not p.is_file() for p in paths):
        raise ValueError('仅支持 EML 文件')
    if sum(p.stat().st_size for p in paths) > 64000000:
        raise ValueError('总计最多 64 MB')
    with ZipFile(dst, 'x') as archive:
        for p, name in zip(paths, entries):
            archive.write(p, name)
    with ZipFile(dst) as archive:
        ok = archive.namelist() == entries and all(
            archive.read(name) == p.read_bytes() for p, name in zip(paths, entries))
    return ok, dict(count=len(paths))


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('JSON 键重复')
    return obj


def settings(app, src, dst, field, value):
    if src.stat().st_size > 2000000:
        raise ValueError('配置超过 2 MB')
    raw = src.read_bytes().decode('utf-8-sig')
    if app == 'vscode':
        if src.suffix.lower() != '.json' or dst.suffix.lower() != '.json':
            raise ValueError('需要 JSON 文件')
        obj = json.loads(raw, object_pairs_hook=unique)
        if not isinstance(obj, dict):
            raise ValueError('需要 JSON 对象')
        if field == 'editor.fontSize' and value.isdecimal() and 8 <= int(value) <= 72:
            setting = int(value)
        elif field == 'editor.wordWrap' and value in ('on', 'off'):
            setting = value
        elif field == 'editor.minimap.enabled' and value in ('true', 'false'):
            setting = value == 'true'
        else:
            raise ValueError('不支持的编辑器配置或值')
        obj[field] = setting
        content = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    else:
        if field not in ('fullscreen', 'video-on-top', 'play-and-exit') or value not in ('0', '1'):
            raise ValueError('不支持的 VLC 配置或值')
        if not re.fullmatch(r'vlcrc(?:[-.][\w-]+)?', dst.name) or src.name != 'vlcrc':
            raise ValueError('源需为 vlcrc，目标例如 vlcrc-new')
        lines = raw.splitlines(keepends=True)
        hits = [i for i, line in enumerate(lines) if re.match(r'^\s*#?\s*'+field+r'\s*=', line)]
        if len(hits) != 1:
            raise ValueError('需要唯一已有配置行')
        i = hits[0]
        lines[i] = field + '=' + value + lines[i][len(lines[i].rstrip('\r\n')):]
        content = ''.join(lines)
    data = content.encode('utf-8')
    with dst.open('xb') as stream:
        stream.write(data)
    return dst.read_bytes() == data, dict(field=field, value=value)
