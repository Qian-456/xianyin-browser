"""One JSON request per invocation. Use only a disposable single-writer workspace."""
import argparse
import json
import os
from pathlib import Path, PureWindowsPath
import shutil
import sys
import time
import zipfile
from desktop.file_tools import pack


def reject_link(path):
    if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
        raise ValueError("links forbidden")


def local(root, name):
    if not isinstance(name, str) or len(name) > 512:
        raise ValueError("relative path required")
    path = root
    for part in name.replace('\\', '/').split('/'):
        if part == '.':
            continue
        if (not part or part.endswith((' ', '.')) or ':' in part
                or PureWindowsPath(part).is_reserved() or '\0' in part):
            raise ValueError("invalid path")
        path /= part
        reject_link(path)
    if path == root or not path.resolve().is_relative_to(root):
        raise ValueError("outside workspace")
    return path


def observe(root):
    rows = []
    for folder, dirs, files in os.walk(root):
        for name in sorted(dirs + files):
            p = Path(folder, name)
            reject_link(p)
            row = dict(path=p.relative_to(root).as_posix(), kind='dir' if name in dirs else 'file')
            if name in files:
                stat = p.stat()
                row.update(bytes=stat.st_size, age_days=int((time.time()-stat.st_mtime)//86400))
                if p.suffix.lower() == '.zip':
                    with zipfile.ZipFile(p) as archive:
                        row['members'] = archive.namelist()[:100]
            rows.append(row)
            if len(rows) > 300:
                raise ValueError("workspace too large")
    return rows


def apply_one(root, action):
    op = action['op']
    dst = local(root, action['dst'])
    if dst.exists():
        raise FileExistsError
    if op == 'mkdir':
        dst.mkdir(parents=True)
    elif op == 'write_text':
        if dst.suffix.lower() != '.txt' or not isinstance(action['text'], str):
            raise ValueError("txt required")
        with dst.open('x', encoding='utf-8', newline='\n') as f:
            f.write(action['text'])
    elif op in ('move', 'copy'):
        src = local(root, action['src'])
        if op == 'move':
            src.rename(dst)
        else:
            if not src.is_file() or src.stat().st_size > 16*1024**2:
                raise ValueError("small files only")
            with src.open('rb') as source, dst.open('xb') as output:
                shutil.copyfileobj(source, output)
    elif op == 'zip':
        pack([local(root, n) for n in action['files']], dst)
    elif op == 'pptx_edit':
        from desktop.presentation import edit_copy
        edit_copy(local(root, action['src']), dst, action['edits'])
    elif op == 'csv_report':
        from desktop.workbook import csv_report
        csv_report(local(root, action['src']), dst, action['group_by'],
                   action['amount'], action.get('minimum'))
    else:
        raise ValueError("unsupported operation")


def execute(root, request):
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("directory required")
    actions = request['actions']
    if not isinstance(actions, list) or len(actions) > 32:
        raise ValueError("invalid batch")
    state = observe(root)
    completed = 0
    error = None
    for action in actions:
        try:
            apply_one(root, action)
            completed += 1
        except (KeyError, ValueError, TypeError, OSError) as exc:
            error = type(exc).__name__
            break
    return dict(completed=completed, error=error, state=observe(root) if actions else state)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError("oversized request")
        print(json.dumps(execute(args.root, json.loads(raw))))
    except Exception as exc:
        print(json.dumps(dict(error=type(exc).__name__)))
        sys.exit(1)
