"""Start the installed desktop shortcut. Observe native windows without reading titles."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import os
import re
import time
from . import native,costs

NAMES = {
    'wps':'WPS Office', 'wps office':'WPS Office', 'chrome':'Google Chrome',
    '谷歌浏览器':'Google Chrome', 'edge':'Microsoft Edge', '360浏览器':'360安全浏览器',
    'markdown':'Markdown编辑器(Plus版)', 'markdown编辑器':'Markdown编辑器(Plus版)',
    'marklite':'Markdown编辑器(Plus版)', 'b站':'哔哩哔哩', '剪映':'剪映专业版',
}


def shortcut(query,roots):
    name = NAMES.get(query.casefold(),query).casefold()
    if not name or any(x in name for x in '\\/:*?"<>|'):
        return None
    for root in roots:
        for item in root.glob('*.lnk'):
            stem = item.stem.casefold()
            if stem!=name and not (name=='libreoffice' and re.fullmatch(r'libreoffice \d+(?:\.\d+)*',stem)):
                continue
            if item.is_file() and not item.is_symlink() and not item.is_junction():
                return item
    return None


def installed_wps(link):
    # Only recognize a local installation in Program Files with
    # the standard homepage target and fixed arguments, never arbitrary links.
    if link.stem.casefold()!='wps office':
        return None
    try:
        from win32com.client import Dispatch
        info = Dispatch('WScript.Shell').CreateShortcut(str(link))
        exe = Path(info.TargetPath)
        for key in ('ProgramFiles(x86)','ProgramFiles'):
            if os.getenv(key) and exe==Path(os.environ[key])/'Kingsoft Office Software/WPS Office/ksolaunch.exe':
                if exe.is_file() and info.Arguments in ('/prometheus /fromksolaunch /from=desktop_shortcut','/prometheus /fromksolaunch'):
                    return exe.parent
    except Exception:
        pass
    return None


def exposed(h):
    u = native.u
    if not u.IsWindowVisible(h) or u.IsIconic(h):
        return False
    r = w.RECT()
    if not u.GetWindowRect(h,c.byref(r)) or r.right-r.left<300 or r.bottom-r.top<80:
        return False
    center = w.POINT((r.left+r.right)//2,(r.top+r.bottom)//2)
    return u.GetAncestor(u.WindowFromPoint(center),2)==h


def belongs(h,folder):
    k = c.WinDLL('kernel32')
    k.OpenProcess.restype = w.HANDLE
    process = k.OpenProcess(0x1000,False,native.pid(h))
    if not process:
        return False
    try:
        buf = c.create_unicode_buffer(4096)
        size = w.DWORD(len(buf))
        if not k.QueryFullProcessImageNameW(w.HANDLE(process),0,buf,c.byref(size)):
            return False
        exe = Path(buf.value)
        return exe.name.lower() in ('wps.exe','ksolaunch.exe') and exe.is_relative_to(folder)
    finally:
        k.CloseHandle(w.HANDLE(process))


def launch(link,stop,wps_folder=None):
    if stop():
        return '已停止。'
    with costs.step('shell_open'):
        os.startfile(str(link))
    if not wps_folder:
        return '已请求系统打开 '+link.stem
    until = time.monotonic()+12
    while not stop() and time.monotonic()<until:
        for h in native.windows():
            kind = native.cls(h)
            if kind in ('KHostSplashShow','OpusApp') and exposed(h) and belongs(h,wps_folder):
                if kind=='KHostSplashShow':
                    return '已显示 WPS 加载页，应用仍在启动。'
                return '已显示 WPS 窗口。'
        time.sleep(.03)
    return '已请求启动 WPS，尚未确认页面显示。'
