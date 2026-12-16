"""Opt-in foreground keyboard smoke test, exclusively on fresh synthetic files."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import uuid

from desktop import native
from desktop.app_launch import exposed
from desktop.feature_run import process_name
from desktop.visual import _send, _key
from desktop.office_native import sheet_data
from trial_native import fixture

SUITES = ('microsoft','wps','libreoffice')


def launch(backend, path):
    office = Path(os.environ['ProgramFiles'])
    kind = path.suffix=='.xlsx'
    if backend=='microsoft':
        exe = office/'Microsoft Office/root/Office16'/('EXCEL.EXE' if kind else 'POWERPNT.EXE')
        args = [str(exe)]
        names = {exe.name.lower()}
    elif backend=='wps':
        from desktop.interfaces import discover
        args = [str(discover('WPS').executable)]
        names = {'wps.exe','wpp.exe','et.exe'}
    else:
        profile = path.parent/('lo-profile-'+path.stem)
        # Test-only profile: keep the original OOXML format on Ctrl+S.
        (profile/'user').mkdir(parents=True)
        (profile/'user/registrymodifications.xcu').write_text(
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
            '<item oor:path="/org.openoffice.Office.Common/Save/Document">'
            '<prop oor:name="WarnAlienFormat" oor:op="fuse"><value>false</value></prop>'
            '</item></oor:items>',encoding='utf8')
        args = [str(office/'LibreOffice/program/soffice.exe'),
                '-env:UserInstallation='+profile.as_uri(),'--nologo','--norestore','--nofirststartwizard']
        names = {'soffice.bin'}
    subprocess.Popen(args+[str(path)])
    return names


def guarded_input(handle, pid, marker, events):
    u = native.u
    if (not handle or native.pid(handle)!=pid or not u.IsWindowEnabled(handle)
            or not exposed(handle) or marker not in native.title(handle)
            or u.GetForegroundWindow()!=handle):
        raise RuntimeError('focus_changed')
    if any(u.GetAsyncKeyState(key)&0x8000 for key in (1,2,16,17,18,27,91,92)):
        raise RuntimeError('user_input')
    _send(events)


def press(vk,ctrl=False,arrow=False):
    flags = int(arrow)
    keys = [_key(vk,flags),_key(vk,flags+2)]
    return [_key(17),*keys,_key(17,2)] if ctrl else keys


def smoke(root,backend,family):
    sheet = family=='sheet'
    source = root/('data.xlsx' if sheet else 'deck.pptx')
    marker = 'XY'+uuid.uuid4().hex[:10]
    target = root/(marker+source.suffix)
    shutil.copyfile(source,target)
    start = time.monotonic()
    names = launch(backend,target)
    stable = 0
    handle = None
    while time.monotonic()-start<38:
        h = native.u.GetForegroundWindow()
        if h and marker in native.title(h) and process_name(h) in names and exposed(h):
            if handle!=h:
                stable, handle = time.monotonic(),h
            if time.monotonic()-stable>2 and native.u.IsWindowEnabled(h):
                break
        else:
            # Wait for the editor to finish starting. No input before binding.
            handle = None
        time.sleep(.08)
    else:
        candidates = [process_name(h) for h in native.windows() if marker in native.title(h)]
        return dict(ok=False,reason='no_bound_foreground',windows=candidates)
    opened = time.monotonic()
    pid = native.pid(h)
    def send(keys):
        guarded_input(h,pid,marker,keys)

    if sheet:
        send(press(36,ctrl=True,arrow=True)+press(39,arrow=True)+press(40,arrow=True))
        time.sleep(.15)
        send(press(57)+press(50)+press(54)+press(13))
    else:
        send(press(77,ctrl=True))
    time.sleep(.35)
    send(press(83,ctrl=True))
    limit = time.monotonic()+14
    while time.monotonic()<limit:
        time.sleep(.2)
        try:
            if sheet:
                cells = sheet_data(target,{'sheet':1})[1]
                ok = cells[2,2][0]==926 and cells[1,6][0]=='KEEP' and cells[1,1][0]=='Region'
            else:
                from pptx import Presentation
                pages = Presentation(str(target)).slides
                ok = len(pages)==3 and any(s.has_text_frame and s.text=='KEEP' for s in pages[-1].shapes)
            if ok:
                return dict(ok=True,open_ms=round((opened-start)*1000))
        except Exception:
            pass
    return dict(ok=False,reason='save_unverified',foreground=native.u.GetForegroundWindow()==h)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--front',action='store_true',required=True)
    parser.add_argument('--backend',choices=SUITES)
    parser.add_argument('--family',choices=['sheet','ppt'])
    opts = parser.parse_args()
    directory = Path(tempfile.mkdtemp(prefix='xy-front-'))
    fixture(directory)
    for family in [opts.family] if opts.family else ['sheet','ppt']:
        for backend in [opts.backend] if opts.backend else SUITES:
            start = time.monotonic()
            try:
                result = smoke(directory,backend,family)
            except Exception as exc:
                result = dict(ok=False,reason=str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__)
            print(json.dumps(dict(backend=backend,family=family,ms=round((time.monotonic()-start)*1000),**result)),flush=True)
            if result.get('reason') in ('focus_changed','user_input'):
                raise SystemExit(2)
