"""Discover Win32 window actions and verify reversible transitions separately."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
import time

from . import native,costs
from .app_launch import exposed


def supported(h):
    u = native.u
    if not h or not u.IsWindowEnabled(h) or not u.IsWindowVisible(h):
        return ()
    style = u.GetWindowLongW(h,-16)
    return tuple(name for name,flag in [('最小化',0x20000),('最大化',0x10000)] if style&flag)


@contextmanager
def front_layer(target):
    """Temporary fixture for the chosen window. Never dismiss another app's dialogs."""
    h,pid = target
    u = native.u
    changed = False
    flags = 0x13
    try:
        with costs.step('prepare_layer'):
            if h and native.pid(h)==pid and u.IsWindowEnabled(h) and not u.GetWindowLongW(h,-20)&8:
                u.SetWindowPos.argtypes = [w.HWND,w.HWND,c.c_int,c.c_int,c.c_int,c.c_int,w.UINT]
                changed = bool(u.SetWindowPos(h,-1,0,0,0,0,flags))
        yield changed
    finally:
        if changed and native.pid(h)==pid:
            with costs.step('restore_layer'):
                u.SetWindowPos(h,-2,0,0,0,0,flags)


def cycle(target,action):
    # Exercise both sides of one switch. Do not count an already matching state.
    h,pid = target
    u = native.u
    if native.pid(h)!=pid or not exposed(h) or action not in supported(h):
        return ['window']
    is_max = bool(u.IsZoomed(h))
    if action=='最大化':
        begin,back = (9,3) if is_max else (3,9)
    else:
        begin,back = 6,(3 if is_max else 9)

    def transition(code):
        if native.pid(h)!=pid or not u.IsWindowEnabled(h):
            return False
        with costs.step('window_transition'):
            u.ShowWindowAsync(h,code)
            end = time.monotonic()+2.5
            while time.monotonic()<end and native.pid(h)==pid:
                if code==6:
                    if u.IsIconic(h):
                        return True
                elif exposed(h) and bool(u.IsZoomed(h))==(code==3):
                    return True
                time.sleep(.025)
        return False
    try:
        changed = transition(begin)
    finally:
        restored = transition(back)
    if not restored:
        return ['restore_failed']
    return ['verified' if changed else 'unverified']
