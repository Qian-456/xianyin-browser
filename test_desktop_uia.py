"""Exercise the real Windows provider on synthetic, never-focused windows."""
from contextlib import contextmanager
import ctypes
import os
import subprocess
import sys
import unittest

from desktop.uia import UIAError, inspect_window, read_lines


def _window(mode):
    from ctypes import wintypes as w
    u = ctypes.windll.user32
    create = u.CreateWindowExW
    create.restype = w.HWND
    create.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                       ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    # WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW, never placed on the user's screen.
    root = create(0x08000080, 'STATIC', 'Fixture', 0x80C00000,
                  -32000, -32000, 280, 160, None, None, None, None)
    assert root
    for i in range(2 if mode == "duplicate" else 1):
        protected = mode == "protected"
        assert create(0, 'EDIT', 'SECRET-FIXTURE' if protected else 'Alpha\r\n行二',
                      0x50000000 | (0x20 if protected else 0x04),
                      5, 40 * i, 220, 40, root, i+1, None, None)
    assert create(0, 'BUTTON', 'Save', 0x50000000, 5, 85, 120, 25, root, 3, None, None)
    u.ShowWindow(root, 4)  # SW_SHOWNOACTIVATE
    print(root, flush=True)
    msg = w.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        u.TranslateMessage(ctypes.byref(msg))
        u.DispatchMessageW(ctypes.byref(msg))


@contextmanager
def window(mode):
    with subprocess.Popen([sys.executable, "-B", __file__, "--fixture", mode],
                          stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        try:
            yield int(proc.stdout.readline())
        finally:
            proc.terminate()


@unittest.skipUnless(os.name == 'nt', "Windows UI Automation")
class WindowsUIA(unittest.TestCase):
    def test_snapshot_and_text(self):
        with window("valid") as hwnd:
            rows = inspect_window(hwnd)
            self.assertTrue(any(r["name"] == "Save" and r["role"] == "Button" for r in rows), rows)
            self.assertNotIn("Alpha", str(rows))
            self.assertEqual(read_lines(hwnd), ["Alpha", "行二"])

    def test_password(self):
        with window("protected") as hwnd:
            rows = inspect_window(hwnd)
            self.assertNotIn("SECRET-FIXTURE", str(rows))
            self.assertNotIn("Edit", [r["role"] for r in rows])
            with self.assertRaises(UIAError):
                read_lines(hwnd)

    def test_multiple_editors(self):
        with window("duplicate") as hwnd:
            with self.assertRaises(UIAError):
                read_lines(hwnd)

    def test_invalid(self):
        for hwnd in (0, -1, True, 2**40, ctypes.windll.user32.GetDesktopWindow()):
            with self.assertRaises(UIAError):
                inspect_window(hwnd)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fixture"]:
        _window(sys.argv[2])
    else:
        unittest.main()
