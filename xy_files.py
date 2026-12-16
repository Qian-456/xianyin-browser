"""Scoped file search and reversible same-directory renames in a single-writer root."""
import json
import os
from pathlib import Path
from datetime import datetime, date
from xianyin_cli import local, reject_link


def find(root, args):
    limit = int(args.get('limit', 300))
    if not 1 <= limit <= 300:
        raise ValueError('limit 1–300')
    day = date.fromisoformat(args['date']) if 'date' in args else None
    query = args.get('query', '').casefold()
    rows = []
    count = 0

    def fail(error):
        raise error

    for folder, dirs, files in os.walk(root, onerror=fail):
        for name in dirs + files:
            count += 1
            if count > 300:
                raise ValueError('workspace too large')
            reject_link(Path(folder, name))
        for name in files:
            if query not in name.casefold():
                continue
            path = Path(folder, name)
            stat = path.stat()
            when = datetime.fromtimestamp(stat.st_mtime)
            if day is None or when.date() == day:
                rows.append(dict(path=path.relative_to(root).as_posix(), bytes=stat.st_size,
                                 modified=when.isoformat()))
    order = args.get('order', 'name')
    rows.sort(key=lambda x: x['path'].casefold())
    if order != 'name':
        rows.sort(key=lambda x: x[{'size':'bytes','time':'modified'}[order]], reverse=True)
    return dict(status='ok', total=len(rows), data=rows[:limit])


def identity(path):
    s = path.stat()
    return [str(s.st_ino), str(s.st_mtime_ns), s.st_size]


def manage(root, leaf, args):
    if leaf == 'find':
        return find(root, args)
    if leaf == 'rename':
        items = [dict(src=args['src'], dst=args['dst'])]
    elif leaf == 'batch':
        prefix = args['prefix']
        if not prefix.strip() or any(c in prefix for c in '/\\:*?"<>|'):
            raise ValueError('invalid prefix')
        names = json.loads(args['files'])
        if not isinstance(names, list):
            raise ValueError('files array required')
        items = []
        for name in names:
            path = local(root, name)
            items.append(dict(src=name, dst=path.with_name(prefix+path.name).relative_to(root).as_posix()))
    else:
        items = json.loads(args['receipt'])
    if not isinstance(items, list) or not 1 <= len(items) <= 300:
        raise ValueError('1–300 files')
    plan, used = [], set()
    for item in items:
        src, dst = (local(root, item[k]) for k in ('src','dst'))
        if (src.parent != dst.parent or not src.is_file() or dst.exists()
                or src in used or dst in used or any(c in dst.name for c in '*?"<>|')):
            raise ValueError('仅支持同目录文件改名，禁止重名和覆盖')
        stamp = identity(src)
        if leaf == 'undo' and stamp != item['stamp']:
            raise ValueError('文件已变更')
        used.update((src,dst))
        plan.append((src,dst,stamp))
    done = []
    try:
        for src,dst,stamp in plan:
            if dst.exists() or identity(src) != stamp:
                raise ValueError('路径已变更')
            src.rename(dst)
            done.insert(0, dict(src=dst.relative_to(root).as_posix(),
                                dst=src.relative_to(root).as_posix(),stamp=stamp))
            if src.exists() or identity(dst) != stamp:
                raise ValueError('改名待核对')
    except (OSError, ValueError) as exc:
        return dict(status='unverified', detail=str(exc), receipt=done)
    return dict(status='verified', count=len(done), receipt=done)
