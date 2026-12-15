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
    if not title.strip() or len(title) >= 511 or not kind or kind == '#32770':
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
