"""Internal command line. No Qt or model imports for discovery."""
import argparse
import json
import sys

from xy_catalog import COMMANDS, GROUPS, describe


def emit(data):
    print(json.dumps(data, ensure_ascii=False, default=str, allow_nan=False), flush=True)


def run(argv, window=None, reply=emit, submit=None):
    if argv[:1] == ['do']:
        if window is not None or submit is not None:
            return dict(status='blocked',reason='terminal_required')
        from xy_quick import route
        return route(argv[1:])
    if argv[:1] == ['search']:
        from xy_search import search
        return search(argv[1:],window is not None)
    if argv == ['session']:
        if window is not None:
            raise ValueError('已在会话内')
        from xy_session import start
        return start()
    path = []
    args = list(argv)
    while args and not args[0].startswith('-') and args[0] not in ('list', 'help'):
        path.append(args.pop(0))
    key = '.'.join(path)
    if args and args[0] == 'help':
        key = '.'.join(path + args[1:])
        args = ['--help']
    help_requested = args in (['--help'], ['-h'])
    if key in GROUPS and (not args or args == ['list'] or help_requested):
        result = describe(key, window is not None, group=True)
        if help_requested or not key:
            result['usage'] = 'xy do "指令" | xy search 关键词 | xy [分组...] list | xy 路径 --help | xy session (交互窗口，输入 JSON 字符串数组)'
        return result
    if key not in COMMANDS:
        raise ValueError('未知路径，请在上级使用 list')
    spec = COMMANDS[key]
    info = describe(key, window is not None)
    if help_requested or args == ['help']:
        return info
    if args == ['list']:
        raise ValueError('叶子操作请用 --help')
    parser = Options(add_help=False, allow_abbrev=False)
    for opt in spec.options:
        name = opt.rstrip('?')
        parser.add_argument('--' + name.replace('_', '-'), required=name == opt,
                            type=int if name in NUMERIC else str)
    values = {k:v for k,v in vars(parser.parse_args(args)).items() if v is not None}
    if info['status'] not in ('ready','check_installation'):
        return dict(status='blocked', reason=info['status'], hint=info['requires'])
    if spec.mode == 'session':
        from xy_session import dispatch
        return dispatch(window, key, values, reply)
    if key=='office.session' and (window is not None or submit is not None):
        return dict(status='blocked',reason='standalone_stdio_required')
    from xy_local import execute
    if submit is not None:
        return submit(execute, key, values, reply)
    return execute(key, values)


NUMERIC = {'window', 'slide', 'table', 'row', 'style_from', 'index', 'line'}


class Options(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def request(argv, window=None, reply=emit, submit=None):
    try:
        if not isinstance(argv, list) or not all(isinstance(s, str) for s in argv):
            raise ValueError('需要字符串数组')
        return run(argv, window, reply, submit)
    except Exception as exc:
        return dict(status='error', error=type(exc).__name__, detail=str(exc)[:400])


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    result = request(sys.argv[1:])
    if result is not None:
        emit(result)
        sys.exit(int(result.get('status') in ('blocked','error','unverified','invalid_arguments')))
