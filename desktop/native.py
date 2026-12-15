"""Windows transport. No global keyboard for structured writes."""
import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass

u = c.WinDLL('user32', use_last_error=True)
WINPROC = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
send = u.SendMessageTimeoutW
send.argtypes = [w.HWND,w.UINT,w.WPARAM,w.LPARAM,w.UINT,w.UINT,c.POINTER(c.c_size_t)]
send.restype = w.LPARAM
u.GetForegroundWindow.restype = w.HWND


def message(hwnd, op, a=0, b=0):
    out = c.c_size_t()
    if not send(hwnd, op, a, b, 2, 900, c.byref(out)):
        raise RuntimeError("窗口无响应")
    return out.value


def windows(parent=None):
    items = []
    callback = WINPROC(lambda h,_: items.append(h) is None)
    if parent:
        u.EnumChildWindows(parent, callback, 0)
    else:
        u.EnumWindows(callback, 0)
    return [h for h in items if u.IsWindowVisible(h)]


def cls(hwnd):
    buf = c.create_unicode_buffer(256)
    u.GetClassNameW(hwnd,buf,len(buf))
    return buf.value


def title(hwnd):
    buf = c.create_unicode_buffer(512)
    u.GetWindowTextW(hwnd,buf,len(buf))
    return buf.value


def pid(hwnd):
    p = w.DWORD()
    u.GetWindowThreadProcessId(hwnd,c.byref(p))
    return p.value


@dataclass(frozen=True)
class Target:
    hwnd: int
    process: int
    name: str
    control: int = 0

    @classmethod
    def bind(cls, hwnd):
        process, name = pid(hwnd), title(hwnd).lstrip('*')
        control = 0
        try:
            control = editor(hwnd)
        except RuntimeError:
            pass
        return cls(hwnd, process, name, control)

    def background_ready(self):
        if not self.control or not self.valid() or u.GetForegroundWindow()==self.hwnd:
            return False
        try:
            return (bool(u.IsWindowEnabled(self.hwnd)) and pid(self.control)==self.process
                    and editor(self.hwnd)==self.control)
        except RuntimeError:
            return False

    def valid(self):
        return bool(self.name and self.process and pid(self.hwnd)==self.process
                    and title(self.hwnd).lstrip('*')==self.name
                    and u.IsWindowVisible(self.hwnd) and not u.IsIconic(self.hwnd))

    def foreground(self):
        return self.valid() and u.GetForegroundWindow()==self.hwnd

    def activate(self):
        if self.valid():
            u.SetForegroundWindow(self.hwnd)
        return self.foreground()


def editor(hwnd):
    if cls(hwnd).lower()!="notepad":
        raise RuntimeError("不是记事本")
    handles = [h for h in windows(hwnd)
               if cls(h).lower() in ('edit','richedit50w','richeditd2dpt','richedit20w')
               and not u.GetWindowLongW(h,-16) & (0x20 | 0x800)
               and u.IsWindowEnabled(h)]
    if len(handles)!=1:
        raise RuntimeError("未找到唯一的记事本编辑区")
    return handles[0]


def text(handle):
    size = message(handle,14)
    if size > 262144:
        raise RuntimeError("文档过大")
    buf = c.create_unicode_buffer(size+2)
    n = message(handle,13,len(buf),c.addressof(buf))
    if n > size or size != message(handle,14):
        raise RuntimeError("读取期间文档变化")
    return buf.value.replace('\r\n','\n').replace('\r','\n')


def read_lines(hwnd):
    return text(editor(hwnd)).split('\n')


def replace_line(hwnd, index, value, before, valid):
    handle = editor(hwnd)
    if not valid() or read_lines(hwnd)!=before:
        raise RuntimeError("编辑区已变化")
    # RichEdit uses one UTF-16 unit per paragraph, standard Edit uses CRLF.
    sep = '\r\n' if cls(handle).lower()=='edit' else '\r'
    units = lambda s: len(s.encode('utf-16-le'))//2
    start = sum(units(s+sep) for s in before[:index])
    end = start+units(before[index])
    message(handle,0xb1,start,end)
    lo, hi = w.DWORD(), w.DWORD()
    message(handle,0xb0,c.addressof(lo),c.addressof(hi))
    if (lo.value,hi.value)!=(start,end) or not valid() or editor(hwnd)!=handle or read_lines(hwnd)!=before:
        raise RuntimeError("选择范围不一致")
    data = c.create_unicode_buffer(value.replace("\n",sep))
    if not valid():
        raise RuntimeError("写入前目标已变化")
    message(handle,0xc2,1,c.addressof(data))



def version(process):
    kernel = c.WinDLL("kernel32")
    kernel.OpenProcess.restype = w.HANDLE
    handle = kernel.OpenProcess(0x1000,False,process)
    if not handle:
        return "unknown"
    try:
        buf = c.create_unicode_buffer(1024)
        size = w.DWORD(len(buf))
        if kernel.QueryFullProcessImageNameW(w.HANDLE(handle),0,buf,c.byref(size)):
            from pathlib import Path
            try:
                return str(Path(buf.value).stat().st_mtime_ns)
            except OSError:
                pass
        return "unknown"
    finally:
        kernel.CloseHandle(w.HANDLE(handle))
