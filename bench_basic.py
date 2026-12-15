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
from contextlib import contextmanager
import tempfile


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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--group',choices=['train','holdout'],default='train')
    parser.add_argument('--run',action='store_true',required=True)
    opt = parser.parse_args()
    root = Path(__file__).parent
    split = json.loads((root/'basic_split.json').read_text(encoding='utf-8-sig'))
    version = subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    print('version',version,opt.group,flush=True)
    output = Path(os.environ['LOCALAPPDATA'])/'XYBasicTrial'/('operations-'+opt.group+'.jsonl')
    counts = Counter()
    for app in split[opt.group]:
        with browser_fixture(app):
            h,pid = select_window(app)
            restore = bool(h and native.u.IsIconic(h))
            rows = []
            try:
                for template in split['tasks']:
                    start = time.perf_counter()
                    req = parse(template.format(app=app))
                    assert req and req.app==app and req.action in ('列出','找到','切换')
                    op = costs.Operation(output,*costs.identify(req),start=start,group=opt.group,version=version)
                    with op.bind():
                        result = perform(req,lambda:False)
                    if not op.finish(result[0]):
                        raise RuntimeError('cost log unavailable')
                    rows.append((result[0],round((time.perf_counter()-start)*1000)))
                    counts[result[0]]+=1
            finally:
                if restore and native.pid(h)==pid and not native.u.IsIconic(h):
                    native.u.ShowWindowAsync(h,7)
            print(app,rows,flush=True)
    print(dict(counts))

if __name__=='__main__':
    main()
