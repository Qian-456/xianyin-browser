"""Send one standard window-close request after an explicit user selection."""
from dataclasses import dataclass
import os
import time

from . import costs, native
from .features import APPS
from .feature_run import process_name


@dataclass(frozen=True)
class Window:
    hwnd: int
    pid: int
    title: str
    kind: str


def snapshot(app, h):
    u = native.u
    pid = native.pid(h)
    if (not pid or pid == os.getpid() or not u.IsWindowVisible(h)
            or u.GetWindow(h, 4) or u.GetWindowLongW(h, -20) & 0x80
            or process_name(h) not in APPS[app]):
        return None
    title, kind = native.title(h), native.cls(h)
    # 360 Zip uses dialog-class frames with both min and max boxes.
    if kind == '#32770' and not (
            app == '360压缩' and '360压缩' in title
            and u.GetWindowLongW(h, -20) & 0x40000
            and u.GetWindowLongW(h, -16) & 0x30000 == 0x30000):
        return None
    if not title.strip() or len(title) >= 511 or not kind:
        return None
    return Window(h, pid, title, kind)


@costs.timed('close_candidates')
def candidates(app):
    return [target for h in native.windows() if (target := snapshot(app, h))]


def request(app, target, stopped):
    h = target.hwnd
    with costs.step('recheck_window'):
        valid = snapshot(app, h) == target and native.u.IsWindowEnabled(h)
    if not valid or stopped():
        costs.status('cancelled' if stopped() else 'blocked')
        return '窗口已变化、有对话框或操作已取消，未发送关闭请求。'
    with costs.step('request_close'):
        if not native.u.PostMessageW(h, 0x0010, 0, 0):  # WM_CLOSE, no global keystrokes
            costs.status('failed')
            return '无法发送关闭请求，未强制退出。'
    costs.status('requested')
    with costs.step('observe_close', tool=False):
        until = time.monotonic() + 1.5
        hidden_since = None
        while not stopped():
            if native.pid(h) != target.pid or not native.u.IsWindow(h):
                costs.status('verified')
                return f'{app} 的所选窗口已关闭。应用可能仍在后台运行。'
            if not native.u.IsWindowVisible(h):
                hidden_since = hidden_since or time.monotonic()
                if time.monotonic() - hidden_since >= .1:
                    return f'{app} 窗口已隐藏，可能已收进托盘，未确认退出。'
            elif not native.u.IsWindowEnabled(h):
                return f'已请求关闭 {app}，请自行处理保存或退出提示。'
            else:
                hidden_since = None
            if time.monotonic() >= until:
                return f'已请求关闭 {app}，窗口仍在，请查看是否有提示。'
            time.sleep(.025)
    return '已发送关闭请求，停止检查。'


@costs.timed('check_app_processes')
def running(app):
    """Check all matching executables in this Windows session, including tray apps."""
    import win32ts
    processes = win32ts.WTSEnumerateProcesses(None, 1, 0)
    session = next(s for s, pid, _, _ in processes if pid == os.getpid())
    return {pid for s, pid, name, _ in processes
            if s == session and name and name.casefold() in APPS[app]}


def exit_app(app, confirmed, stopped):
    """Gracefully request exit, never kill a process or accept a dialog."""
    def report(status, message):
        costs.status(status)
        return message

    pending = list(confirmed)
    if not pending or len(set(pending)) != len(pending):
        return report('blocked', '没有可退出的主窗口，未操作后台进程。')
    sent = 0
    while pending:
        if stopped():
            return report('cancelled', f'已停止，已请求关闭 {sent} 个窗口。')
        current = candidates(app)
        if (set(current) != set(pending)
                or any(not native.u.IsWindowEnabled(t.hwnd) for t in current)):
            return report('blocked', f'{app} 窗口已变化或有对话框，已暂停。')
        target = pending.pop(0)
        outcome = request(app, target, stopped)
        if stopped():
            return report('cancelled', '已停止检查，之前发出的请求仍可能生效。')
        if native.pid(target.hwnd) == target.pid and native.u.IsWindowVisible(target.hwnd):
            return outcome
        # Wait for a temporarily hidden frame to be destroyed before
        # processing another one. A persistent tray window stops the batch.
        if pending and native.pid(target.hwnd) == target.pid:
            with costs.step('settle_window', tool=False):
                until = time.monotonic() + 2
                while native.pid(target.hwnd) == target.pid:
                    if stopped() or native.u.IsWindowVisible(target.hwnd) or time.monotonic() >= until:
                        return outcome
                    time.sleep(.04)
        sent += 1
    with costs.step('wait_for_exit', tool=False):
        deadline = time.monotonic() + 6
        while not stopped():
            if not running(app):
                return report('verified', f'{app} 已退出，当前会话内未检测到匹配进程。')
            if time.monotonic() >= deadline:
                return report('requested', f'{app} 仍有进程，可能驻留托盘。未强制退出。')
            time.sleep(.16)
    return report('cancelled', '已停止检查。')
