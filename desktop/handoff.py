"""Observe a delegated launch without assigning browser controls to a website."""
from . import costs,native
from .app_launch import exposed
from .features import APPS
from .feature_run import process_name
from time import monotonic,sleep
from pathlib import Path
import subprocess

# Verified desktop shortcut identity. Never forward arbitrary shortcut arguments.
HANDLERS = {'网址导航':('kismain.exe','/dskdubaeico')}
HOSTS = frozenset(name for app in ('Chrome','360安全浏览器','Edge') for name in APPS[app])


def visible_host(app,h):
    return bool(h and exposed(h) and process_name(h) in HOSTS and app in native.title(h))


def observe(app,link,stop):
    if not link or app not in HANDLERS or stop():
        return 'no_link'
    from win32com.client import Dispatch
    obj = Dispatch('WScript.Shell').CreateShortcut(str(link))
    exe = Path(obj.TargetPath)
    name,arg = HANDLERS[app]
    if (exe.name.casefold()!=name or obj.Arguments.strip().lower()!=arg or
            not exe.is_absolute() or str(exe).startswith('\\') or not exe.is_file()):
        return 'unverified_link'
    if visible_host(app,native.u.GetForegroundWindow()):
        return 'existing_host'
    with costs.step('dispatch'):
        subprocess.Popen([str(exe),arg])
    until = monotonic()+10
    with costs.step('observe_host',tool=False):
        while not stop() and monotonic()<until:
            if visible_host(app,native.u.GetForegroundWindow()):
                return 'host_observed'
            sleep(.1)
    return 'unverified_host'
