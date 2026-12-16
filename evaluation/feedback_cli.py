"""Offline discovery experiments. Never import a scanned script or run its commands."""
import argparse
import ast
import json
from pathlib import Path
from tempfile import TemporaryDirectory


def inspect_parser(path):
    """Recover literal argparse subcommands and flags, without evaluating Python."""
    tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    result = {}
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        names = {}
        for stmt in scope.body:
            expr = getattr(stmt, 'value', None)
            if not isinstance(expr, ast.Call) or not isinstance(expr.func, ast.Attribute):
                continue
            receiver = expr.func.value
            if not isinstance(receiver, ast.Name):
                continue
            method = expr.func.attr
            if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name):
                target = stmt.targets[0].id
                if receiver.id == 'argparse' and method == 'ArgumentParser':
                    names[target] = ''
                elif method == 'add_subparsers' and receiver.id in names:
                    names[target] = names[receiver.id]
                elif method == 'add_parser' and receiver.id in names and expr.args:
                    name = expr.args[0]
                    if isinstance(name, ast.Constant) and isinstance(name.value, str):
                        key = (names[receiver.id] + ' ' + name.value).strip()
                        names[target] = key
                        result.setdefault(key, [])
            if method == 'add_argument' and receiver.id in names:
                for arg in expr.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        result.setdefault(names[receiver.id], []).append(arg.value)
    return result


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def infer(before, after):
    """Only the existing local VS Code copy command may run, on temporary files."""
    from xy import request
    from xy_apps import unique
    if max(len(before), len(after)) > 2_000_000:
        return {'status': 'too_large'}
    try:
        old, new = [json.loads(s, object_pairs_hook=unique) for s in (before, after)]
        if not isinstance(old, dict) or not isinstance(new, dict):
            return {'status': 'invalid'}
        changed = old.keys() ^ new.keys()
        changed.update(k for k in old.keys() & new.keys() if canonical(old[k]) != canonical(new[k]))
        target = canonical(new)
    except (ValueError, RecursionError):
        return {'status': 'invalid'}
    if len(changed) != 1:
        return {'status': 'ambiguous' if changed else 'unchanged'}
    key = changed.pop()
    if key not in new or type(new[key]) not in (int, str, bool):
        return {'status': 'unsupported'}
    val = new[key] if isinstance(new[key], str) else canonical(new[key])
    if len(val) > 32 or len(key) > 80:
        return {'status': 'unsupported'}
    cmd = ['file', 'settings', 'vscode']
    help_info = request(cmd + ['--help'])
    expected = {'--root', '--src', '--dst', '--field', '--value'}
    if help_info.get('status') != 'ready' or set(help_info['options']) != expected:
        return {'status': 'unavailable'}
    with TemporaryDirectory() as temp:
        root = Path(temp)
        (root/'in.json').write_text(before, encoding='utf8')
        args = ['--src', 'in.json', '--dst', 'out.json', '--field', key, '--value', val]
        reply = request(cmd + ['--root', temp] + args)
        if reply['status'] != 'verified':
            return {'status': 'rejected'}
        saved = json.loads((root/'out.json').read_text('utf8'))
        if canonical(saved) != target:
            return {'status': 'mismatch'}
    return {'status': 'verified', 'template': cmd + ['--root', '$root', '--src', '$src',
            '--dst', '$dst', '--field', key, '--value', '$value']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='mode', required=True)
    scan = sub.add_parser('scan')
    scan.add_argument('script', type=Path)
    diff = sub.add_parser('compare')
    diff.add_argument('before', type=Path)
    diff.add_argument('after', type=Path)
    args = parser.parse_args()
    if args.mode == 'scan':
        result = inspect_parser(args.script)
    else:
        result = infer(args.before.read_text('utf-8-sig'), args.after.read_text('utf-8-sig'))
    print(json.dumps(result))
