"""Shared window selection and bounded navigation for local apps."""
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from . import native,costs
from .app_launch import exposed
from .features import APPS


def process_name(h):
    k = c.WinDLL('kernel32')
    k.OpenProcess.restype = w.HANDLE
    p = k.OpenProcess(0x1000,False,native.pid(h))
    if not p:
        return ''
    try:
        buf = c.create_unicode_buffer(4096)
        if k.QueryFullProcessImageNameW(w.HANDLE(p),0,buf,c.byref(w.DWORD(len(buf)))):
            return Path(buf.value).name.casefold()
        return ''
    finally:
        k.CloseHandle(w.HANDLE(p))


def windows(app):
    names = APPS[app]
    def usable(h):
        if native.u.GetWindow(h,4) or native.u.GetWindowLongW(h,-20)&0x80:
            return False
        return native.u.IsWindowEnabled(h) and process_name(h) in names
    return [(h,native.pid(h)) for h in native.windows() if usable(h)]


@costs.timed('locate_window')
def select_window(app):
    targets = windows(app)
    if len(targets)==1:
        return targets[0]
    visible = [t for t in targets if exposed(t[0])]
    return visible[0] if len(visible)==1 else (None,len(targets))


def switch_target(app):
    target = select_window(app)
    if target[0] is None and target[1]>1:
        # EnumWindows is in Z order. Restore only for an explicit switch.
        choices = windows(app)
        if choices and all(native.u.IsIconic(h) and native.pid(h)==pid for h,pid in choices):
            return choices[0]
    return target


def prepare(app,link,stop):
    if stop():
        return 'stopped'
    if windows(app):
        return 'existing'
    if not APPS[app]:
        return 'launcher'
    if not link:
        return 'no_link'
    from .app_launch import launch
    with costs.step('launch'):
        launch(link,stop)
    with costs.step('wait_window',tool=False):
        until = time.monotonic()+12
        while not stop() and time.monotonic()<until:
            if windows(app):
                return 'appeared'
            time.sleep(.08)
    return 'stopped' if stop() else 'no_window'


@costs.timed('uia')
def probe(target,request,stop):
    args = [*target,request.action,request.feature]
    proc = subprocess.Popen([sys.executable,'-B','-m','desktop.feature_probe'],
                cwd=Path(__file__).resolve().parents[1],stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    data = json.dumps(args).encode('ascii')
    deadline = time.monotonic()+8
    try:
        while not stop() and time.monotonic()<deadline:
            try:
                output,_ = proc.communicate(data,timeout=.1)
                return json.loads(output)
            except subprocess.TimeoutExpired:
                data = None
        return ['stopped' if stop() else 'timeout']
    except (OSError,ValueError):
        return ['provider']
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()


PAGES = {'下载记录':'downloads','历史记录':'history','设置':'settings','新标签页':'newtab',
         '收藏夹':'bookmarks','扩展程序':'extensions'}


def browser_path(app):
    folder = {'Chrome':'Google/Chrome/Application/chrome.exe',
              'Edge':'Microsoft/Edge/Application/msedge.exe'}.get(app)
    if folder:
        for key in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
            if os.getenv(key):
                exe = Path(os.environ[key])/folder
                if exe.is_file():
                    return exe
    return None


def direct_page(req):
    return req.action=='打开' and req.app in ('Chrome','Edge') and req.feature in PAGES


def perform(req,stop):
    if stop():
        return ['stopped']
    if req.action=='组件':
        return component(req,stop)
    if direct_page(req):
        exe = browser_path(req.app)
        if not exe:
            return ['absent']
        page = PAGES[req.feature]
        if req.app=='Edge' and page=='bookmarks':
            page = 'favorites'
        with costs.step('browser_page'):
            subprocess.Popen([str(exe),req.app.lower()+'://'+page+'/'])
        return ['requested']
    if not APPS[req.app]:
        return ['launcher']
    h,pid = switch_target(req.app) if req.action=='切换' else select_window(req.app)
    if h is None:
        return ['ambiguous' if pid else 'absent']
    if stop() or native.pid(h)!=pid:
        return ['window']
    u = native.u
    if req.action in ('最大化','最小化','还原'):
        with costs.step('resize_window'):
            u.ShowWindowAsync(h,{'最大化':3,'最小化':6,'还原':9}[req.action])
    else:
        from .wps_writer import show
        with costs.step('show_window'):
            show(h)
    end = time.monotonic()+2
    while not stop() and native.pid(h)==pid and time.monotonic()<end:
        if req.action=='最小化':
            if u.IsIconic(h):
                return ['window_ok']
        elif exposed(h):
            if req.action=='切换' or req.action=='最大化' and u.IsZoomed(h) or req.action=='还原' and not u.IsZoomed(h):
                return ['window_ok']
            if req.action in ('列出','找到','打开'):
                return probe((h,pid),req,stop)
        time.sleep(.03)
    return ['window']


@costs.timed('office_component')
def component(req,stop):
    if req.app=='LibreOffice':
        from .launcher import app_args
        kind = {'表格':'calc','演示':'impress','文字':'writer'}[req.feature]
        args = app_args(kind)
        if not Path(args[0]).is_file():
            return ['absent']
        subprocess.Popen(args)
        return ['requested']
    import pythoncom
    from win32com.client import DispatchEx
    sheet = req.feature=='表格'
    prog,cls = ('ket.Application','XLMAIN') if sheet else ('kwpp.Application','PP12FrameClass')
    pythoncom.CoInitialize()
    try:
        prior = set(native.windows())
        with costs.step('connect',tool=False):
            app = DispatchEx(prog)
        if stop():
            return ['stopped']
        app.Visible = True
        group = app.Workbooks if sheet else app.Presentations
        count = group.Count
        if stop():
            return ['stopped']
        with costs.step('new_blank',tool=False):
            doc = group.Add()
        if group.Count!=count+1 or doc is None:
            return ['requested']
        from .wps_writer import show
        end = time.monotonic()+4
        while not stop() and time.monotonic()<end:
            targets = [h for h in native.windows() if h not in prior and
                       native.cls(h)==cls and process_name(h)=='wps.exe']
            if len(targets)==1:
                h = targets[0]
                show(h)
                if exposed(h):
                    return ['component']
            time.sleep(.06)
        return ['requested']
    finally:
        pythoncom.CoUninitialize()


def describe(req,result):
    code,*values = result
    if code=='listed':
        return f'{req.app} · 当前可见入口\n'+'、'.join(values)
    msg = {
        'window_ok':'已核实窗口状态','component':'已打开空白文稿并核实窗口',
        'opened':'已核实选中或展开','focused':'输入框已获得焦点','found':'已找到唯一可见控件',
        'requested':'已发出请求，尚未核实目标页面。','missing':'未识别到对应的可见入口。',
        'multiple':'有多个同名入口，未点击。','limited':'控件过多，无法核实唯一性，未点击。',
        'window':'窗口被遮挡或已变化，请切回目标应用。','ambiguous':'有多个窗口，请先切到需要的那一个。',
        'absent':'未找到窗口，请先打开应用。','launcher':'该入口会转到其他程序，请指定实际打开的应用。',
        'unsupported':'此控件不支持直接打开。','timeout':'控件响应超时，请核对界面，不自动重试。',
        'stopped':'已停止。','provider':'应用未提供可用控件或操作未核实。',
    }.get(code,'未核实。')
    return f'{req.app} · {req.action}{req.feature} · {msg}'
