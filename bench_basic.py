"""Opt-in, local, app-level smoke test. No clicks on account controls or raw UI logs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import time
from desktop import native,costs
import os
from desktop.features import parse
from desktop.feature_run import perform,select_window,windows
from contextlib import contextmanager,ExitStack
import tempfile
from uuid import uuid4
from desktop.feature_run import prepare
from desktop.features import LABELS,Request
from desktop.app_launch import shortcut
from desktop.launcher import desktop_dirs


@contextmanager
def browser_fixture(app):
    # Only start a private blank browser if there is no user window to test.
    from desktop.feature_run import browser_path
    exe = browser_path(app)
    if not exe or windows(app):
        yield
        return
    profile = tempfile.TemporaryDirectory(prefix='xy-basic-',ignore_cleanup_errors=True)
    temp = profile.name
    p = subprocess.Popen([str(exe),'--no-first-run','--no-default-browser-check',
                        '--disable-background-networking','--user-data-dir='+temp,
                        '--force-renderer-accessibility','about:blank'],
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        until = time.monotonic()+15
        while time.monotonic()<until and not any(pid==p.pid for _,pid in windows(app)):
            time.sleep(.1)
        yield
    finally:
        for h,pid in windows(app):
            if pid==p.pid and p.poll() is None:
                native.u.PostMessageW(h,16,0,0)
        try:
            p.wait(timeout=6)
            profile.cleanup()
        except subprocess.TimeoutExpired:
            pass



FIXED = {'搜索框','设置','菜单'}


def installed_link(app):
    # Restrict unattended preparation to local installed applications.
    from win32com.client import Dispatch
    from desktop.features import APPS
    link = shortcut(app,desktop_dirs())
    if not link or not APPS[app]:
        return None
    obj = Dispatch('WScript.Shell').CreateShortcut(str(link))
    exe = Path(obj.TargetPath)
    aliases = {'WPS':'ksolaunch.exe','LibreOffice':'soffice.exe','豆包':'doubao.dll.helper.exe'}
    if (exe.name.casefold() in (*APPS[app],aliases.get(app)) and exe.is_absolute()
            and not str(exe).startswith('\\') and exe.is_file()):
        return link


def queue(previous,found):
    return sorted((set(previous)|set(found)).intersection(LABELS)-FIXED)


def run_app(app,tasks,opt,folder,version):
    record = {'version':version,'app':app,'rows':[]}
    path = folder/(app+'.json')
    index = folder.parent/'catalog'/(app+'.json')
    previous = json.loads(index.read_text('utf8')) if index.exists() else []
    counts = Counter()

    hints = set()

    def measure(req,phase,fn,start=None):
        op = costs.Operation(folder/'operations.jsonl',*costs.identify(req),start=start,
                             group=opt.group,version=version)
        op.row['phase'] = phase
        try:
            with op.bind():
                result = fn()
        except Exception:
            result = ['provider']
        hints.update(op.row.get('visual_candidates',[]))
        if not op.finish(result[0]):
            raise RuntimeError('cost log unavailable')
        record['rows'].append({k:op.row[k] for k in
            ('id','action','feature','result','elapsed_ms','phase','tool_calls')})
        if phase=='fixed':
            counts[result[0]]+=1
        return result

    if opt.prepare:
        def ready():
            if windows(app):
                return ['existing']
            if opt.verify_handoff:
                from desktop.handoff import HANDLERS,observe
                if app in HANDLERS:
                    return [observe(app,shortcut(app,desktop_dirs()),lambda:False)]
            with costs.step('shortcut'):
                link = installed_link(app)
            return [prepare(app,link,lambda:False)]
        measure(Request(app,'准备'),'prepare',ready)
    minimized = [(h,pid) for h,pid in windows(app) if native.u.IsIconic(h)]
    stack = ExitStack()
    try:
        if opt.front:
            from desktop.feature_run import switch_target
            from desktop.platform_actions import front_layer
            target = switch_target(app)
            if not target[0] and target[1]>1:
                # The fixture may present the topmost existing window. Never write into it.
                target = next(iter(windows(app)),(None,0))
            measure(Request(app,'前台准备'),'fixture',
                    lambda:['raised' if stack.enter_context(front_layer(target)) else 'unchanged'])
        found = []
        for template in tasks:
            start = time.perf_counter()
            req = parse(template.format(app=app))
            assert req and req.app==app and req.action in ('列出','找到','切换')
            result = measure(req,'fixed',lambda:perform(req,lambda:False),start)
            if result[0]=='listed':
                found = result[1:]
        record['discovered'] = found
        if opt.repeat_all:
            req = parse(tasks[0].format(app=app))
            measure(req,'repeat',lambda:perform(req,lambda:False))
        if opt.repeat:
            for template in tasks[1:]:
                start = time.perf_counter()
                req = parse(template.format(app=app))
                check = measure(req,'repeat',lambda:perform(req,lambda:False),start)
                if check[0]=='listed':
                    found = sorted(set(found)|set(check[1:]))
                    record['discovered'] = found
            from desktop.feature_run import probe,exposed
            h,pid = select_window(app)
            if h and exposed(h):
                req = Request(app,'统计')
                stats = measure(req,'diagnostic',lambda:probe((h,pid),req,lambda:False))
                if stats[0]=='counts':
                    record['probe_counts'] = stats[1:]
        if opt.catalog:
            record['visual_candidates'] = sorted(hints)
            extra = queue(previous,[*found,*hints])
            index.parent.mkdir(exist_ok=True)
            index.write_text(json.dumps(extra,ensure_ascii=False),'utf8')
            for key in extra:
                req = Request(app,'找到',key)
                measure(req,'extra',lambda:perform(req,lambda:False))
            if opt.repeat_all:
                for key in extra:
                    req = Request(app,'找到',key)
                    measure(req,'extra_repeat',lambda:perform(req,lambda:False))
        if opt.window_actions:
            from desktop.platform_actions import cycle,supported
            target = select_window(app)
            record['window_actions'] = supported(target[0])
            for action in record['window_actions']:
                for phase in ('window_first','window_repeat'):
                    measure(Request(app,action+'往返'),phase,lambda:cycle(target,action))
    finally:
        if opt.front:
            measure(Request(app,'恢复层级'),'fixture',lambda:[stack.close() or 'released'])
        for h,pid in minimized:
            if native.pid(h)==pid and not native.u.IsIconic(h):
                native.u.ShowWindowAsync(h,7)
    path.write_text(json.dumps(record,ensure_ascii=False,indent=2),'utf8')
    print(app,[(r['result'],round(r['elapsed_ms'])) for r in record['rows'] if r['phase'] in ('prepare','fixed')],
          record.get('probe_counts'), 'extra',dict(Counter(r['result'] for r in record['rows'] if r['phase']=='extra')),flush=True)
    return counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--group',choices=['train','holdout'],default='train')
    parser.add_argument('--run',action='store_true',required=True)
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--catalog',action='store_true')
    parser.add_argument('--repeat',action='store_true')
    parser.add_argument('--verify-handoff',action='store_true')
    parser.add_argument('--local-ocr',action='store_true')
    parser.add_argument('--repeat-all',action='store_true')
    parser.add_argument('--front',action='store_true')
    parser.add_argument('--window-actions',action='store_true')
    opt = parser.parse_args()
    if opt.repeat_all:
        opt.repeat = opt.catalog = True
    os.environ['XY_LOCAL_OCR'] = '1' if opt.local_ocr else '0'
    os.environ['XY_OCR_SCOPE'] = opt.group
    root = Path(__file__).parent
    split = json.loads((root/'basic_split.json').read_text(encoding='utf-8-sig'))
    version = subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    folder = Path(os.environ['LOCALAPPDATA'])/'XYBasicTrial'/opt.group/(
        time.strftime('%Y%m%d-%H%M%S')+'-'+version[:8]+'-'+uuid4().hex[:6])
    folder.mkdir(parents=True)
    print('version',version,opt.group,folder.name,flush=True)
    counts = Counter()
    for app in split[opt.group]:
        if opt.prepare:
            counts.update(run_app(app,split['tasks'],opt,folder,version))
        else:
            with browser_fixture(app):
                counts.update(run_app(app,split['tasks'],opt,folder,version))
    print(dict(counts))


if __name__=='__main__':
    main()
