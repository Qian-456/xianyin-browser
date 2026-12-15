"""Windows UIA read-only adapter. Isolate providers and bound latency per query."""
import ctypes as c
import json
import os
from pathlib import Path
import subprocess
import sys


class UIAError(RuntimeError):
    pass


# UIAutomationClient.h, IUIAutomation and IUIAutomationElement vtable offsets.
# The native client enables Win32 proxy providers absent in managed ControlView.
_P = c.c_void_p
_ROLES = {
    50000: 'Button', 50002: 'CheckBox', 50003: 'ComboBox', 50004: 'Edit',
    50005: 'Hyperlink', 50006: 'Image', 50007: 'ListItem', 50008: 'List',
    50009: 'Menu', 50010: 'MenuBar', 50011: 'MenuItem', 50012: 'ProgressBar',
    50013: 'RadioButton', 50014: 'ScrollBar', 50015: 'Slider', 50016: 'Spinner',
    50017: 'StatusBar', 50018: 'Tab', 50019: 'TabItem', 50020: 'Text',
    50021: 'ToolBar', 50023: 'Tree', 50024: 'TreeItem', 50025: 'Custom',
    50026: 'Group', 50028: 'DataGrid', 50029: 'DataItem', 50030: 'Document',
    50032: 'Window', 50033: 'Pane', 50036: 'Table', 50037: 'TitleBar',
}


def _guid(text):
    buf = c.create_string_buffer(16)
    if c.windll.ole32.CLSIDFromString(text, buf):
        raise UIAError("bad GUID")
    return buf


def _get(ptr, slot, *args, kind=_P):
    """HRESULT getter with an out parameter. Used only in a short-lived helper."""
    if not ptr:
        raise UIAError("provider unavailable")
    out = kind()
    params = (*args, c.pointer(out))
    method = c.WINFUNCTYPE(c.c_long, _P, *(type(i) for i in params))
    address = c.cast(ptr, c.POINTER(c.POINTER(_P)))[0][slot]
    if method(address)(ptr, *params) < 0:
        raise UIAError("UIA call failed")
    return out


def _string(ptr):
    if not ptr:
        return ""
    try:
        size = c.windll.oleaut32.SysStringLen(ptr)
        if size > 65536:
            raise UIAError("text exceeds limit")
        return c.wstring_at(ptr, size)
    finally:
        c.windll.oleaut32.SysFreeString(ptr)


def _worker(hwnd, read):
    user = c.windll.user32
    if not user.IsWindow(hwnd) or hwnd in (user.GetDesktopWindow(), user.GetShellWindow()):
        raise UIAError("invalid window")
    ole = c.windll.ole32
    client = _P()
    if ole.CoInitializeEx(None, 0) < 0 or ole.CoCreateInstance(
            _guid('{ff48dba4-60ef-4201-aa87-54103eef594e}'), None, 1,
            _guid('{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}'), c.byref(client)):
        raise UIAError("UIA unavailable")

    # All COM references remain in this disposable worker. No live references
    # or provider errors cross the boundary into the browser.
    walker = _get(client, 14)  # ControlViewWalker
    queue = [_get(client, 6, _P(hwnd))]  # ElementFromHandle
    rows, editors = [], []
    clipped = False
    for node in queue:
        if _get(node, 35, kind=c.c_int).value:  # CurrentIsPassword
            if read:
                raise UIAError("protected")
            continue
        role = _ROLES.get(_get(node, 21, kind=c.c_int).value, 'Unknown')
        enabled = bool(_get(node, 28, kind=c.c_int).value)
        name = ''
        if not read and role in ('Button','Menu','MenuItem','TabItem','CheckBox','RadioButton','ToolBar'):
            name = _string(_get(node, 23))[:100]
        rows.append(dict(role=role, name=name, enabled=enabled))
        if role in ('Edit', 'Document'):
            editors.append(node)
            continue  # never enumerate document text
        child = _get(walker, 4, node)  # first child
        while child:
            if len(queue) >= 192:
                clipped = True
                break
            queue.append(child)
            child = _get(walker, 6, child)  # next sibling
    if not read:
        if clipped and rows:
            rows[-1]["truncated"] = True
        return rows
    if clipped or len(editors) != 1:
        raise UIAError("ambiguous editor")
    editor = editors[0]
    if _get(editor, 35, kind=c.c_int).value or not _get(editor, 28, kind=c.c_int).value:
        raise UIAError("protected or disabled")
    value = _get(editor, 16, c.c_int(10002))  # ValuePattern
    if value:
        return _string(_get(value, 4)).splitlines()
    pattern = _get(editor, 16, c.c_int(10014))  # TextPattern
    document = _get(pattern, 7)  # DocumentRange
    return _string(_get(document, 12, c.c_int(65537))).splitlines()


def _query(hwnd: int, read: bool) -> list:
    if os.name != "nt" or type(hwnd) is not int or not 0 < hwnd <= 0xffffffff:
        raise UIAError("invalid window")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()), str(hwnd), str(int(read))],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=8, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode:
            raise UIAError("UIA unavailable, protected or ambiguous")
        data = json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise UIAError("UIA timeout") from None
    except (OSError, ValueError):
        raise UIAError("UIA bridge unavailable") from None
    if not isinstance(data, list):
        raise UIAError("invalid UIA result")
    return data


def inspect_window(hwnd: int) -> list[dict]:
    """Read up to 192 UIA controls without password subtrees or document text."""
    return _query(hwnd, False)


def read_lines(hwnd: int) -> list[str]:
    """Read a unique enabled editor. Never choose among multiple candidates."""
    return _query(hwnd, True)


if __name__ == "__main__":
    try:
        print(json.dumps(_worker(int(sys.argv[1]), sys.argv[2] == '1'), ensure_ascii=True))
    except Exception:
        sys.exit(1)
