"""Pixel-only, synchronous Notepad adapter. Call on a worker thread.

Scope: a focused, unscrolled Edit/RichEdit with one short ASCII word per line.
Window handles and rectangles are used for input safety and pixel cropping only.
No control text, clipboard, files or accessibility tree enter the OCR path.
"""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
from functools import lru_cache
import io
import re
import threading
from typing import Callable

from PIL import ImageGrab


class _GUI(c.Structure):
    _fields_ = [('size', w.DWORD), ('flags', w.DWORD)] + [
        (s, w.HWND) for s in ('active', 'focus', 'capture', 'menu', 'move', 'caret')
    ] + [('cursor', w.RECT)]


class _Keyboard(c.Structure):
    _fields_ = [('vk', w.WORD), ('scan', w.WORD), ('flags', w.DWORD),
                ('time', w.DWORD), ('extra', c.c_size_t)]


class _Mouse(c.Structure):
    _fields_ = [('x', w.LONG), ('y', w.LONG), ('data', w.DWORD),
                ('flags', w.DWORD), ('time', w.DWORD), ('extra', c.c_size_t)]


class _Payload(c.Union):
    _fields_ = [('keyboard', _Keyboard), ('mouse', _Mouse)]


class _Input(c.Structure):
    _fields_ = [('type', w.DWORD), ('payload', _Payload)]


@lru_cache(maxsize=1)
def _user():
    u = c.WinDLL('user32', use_last_error=True)
    u.GetForegroundWindow.restype = w.HWND
    u.GetAsyncKeyState.restype = w.SHORT
    return u


def _editor(hwnd):
    u = _user()
    gui = _GUI(size=c.sizeof(_GUI))
    if not hwnd or u.GetForegroundWindow() != hwnd or not u.GetGUIThreadInfo(0, c.byref(gui)):
        raise RuntimeError('visual_not_foreground')
    if not gui.focus or gui.active != hwnd or gui.flags & 0x1e or gui.capture:
        raise RuntimeError('visual_focus_busy')
    if gui.focus != hwnd and not u.IsChild(w.HWND(hwnd), w.HWND(gui.focus)):
        raise RuntimeError('visual_focus_lost')
    name = c.create_unicode_buffer(128)
    u.GetClassNameW(w.HWND(gui.focus), name, len(name))
    if not re.fullmatch(r'edit|richedit\w*', name.value, re.I):
        raise RuntimeError('visual_focus_not_editor')
    return gui.focus


def _frame(hwnd):
    u = _user()
    if not hwnd or not u.IsWindowVisible(w.HWND(hwnd)) or u.IsIconic(w.HWND(hwnd)):
        raise RuntimeError('visual_window_unavailable')
    if u.IsHungAppWindow(w.HWND(hwnd)):
        raise RuntimeError('visual_window_hung')
    return ImageGrab.grab(window=hwnd)


def capture(hwnd: int) -> bytes:
    """Capture just the target window, including its non-client area."""
    output = io.BytesIO()
    _frame(hwnd).save(output, format='PNG')
    return output.getvalue()


def _crop(hwnd, focus):
    u = _user()
    origin, client, parent = w.POINT(), w.RECT(), w.RECT()
    if not (u.GetWindowRect(w.HWND(hwnd), c.byref(parent)) and
            u.GetClientRect(w.HWND(focus), c.byref(client)) and
            u.ClientToScreen(w.HWND(focus), c.byref(origin))):
        raise RuntimeError('visual_rect_unavailable')
    image = _frame(hwnd)
    sx = image.width / max(1, parent.right - parent.left)
    sy = image.height / max(1, parent.bottom - parent.top)
    x, y = origin.x - parent.left, origin.y - parent.top
    box = (round(x*sx), round(y*sy), round((x+client.right)*sx), round((y+client.bottom)*sy))
    if min(box[:2]) < 0 or box[2] > image.width or box[3] > image.height:
        raise RuntimeError('visual_clipped_editor')
    return image.crop(box)


def _rows(image):
    """Find text baselines by vertical projection. Reject ambiguous spacing."""
    import cv2
    import numpy as np

    gray = np.asarray(image.convert('L'))
    if min(gray.shape) < 15 or gray.size > 24_000_000:
        raise RuntimeError('visual_bad_frame')
    background = int(np.median(gray))
    ink = cv2.absdiff(gray, background)
    # Ignore slim borders, scrollbar and insertion caret, not entire short words.
    ink[:, -min(20, gray.shape[1]//10):] = 0
    mask = (ink > 56).astype('uint8')
    mask[:, mask.sum(0) > gray.shape[0] * .8] = 0
    mask[mask.sum(1) > gray.shape[1] * .8, :] = 0
    n, ids, stats, _ = cv2.connectedComponentsWithStats(mask)
    for i in range(1, n):
        x, y, width, height, area = stats[i]
        if width <= 2 and height >= 13 or area < 2:
            patch = ids[y:y+height, x:x+width]
            patch[patch == i] = 0
    ys = np.flatnonzero((ids > 0).sum(1) >= 3)
    if not len(ys):
        raise RuntimeError('visual_no_text')
    bands = np.split(ys, np.flatnonzero(np.diff(ys) > 2)+1)
    if len(bands) > 32:
        raise RuntimeError('visual_too_many_lines')
    rows, centers, heights = [], [], []
    for band in bands:
        y, end = int(band[0]), int(band[-1])+1
        xs = np.flatnonzero((ids[y:end] > 0).any(axis=0))
        x, right = int(xs[0]), int(xs[-1])+1
        h = end-y
        if h < 5 or right-x < 5 or right-x > 48*h:
            raise RuntimeError('visual_ambiguous_line')
        patch = ink[y:end, x:right].copy()
        patch[ids[y:end, x:right] == 0] = 0
        margin = max(2, round(.33*h))
        padded = cv2.copyMakeBorder(patch, margin, margin, margin, margin, cv2.BORDER_CONSTANT)
        rows.append(cv2.cvtColor(255-padded, cv2.COLOR_GRAY2BGR))
        centers.append((y+end)/2)
        heights.append(h)
    if (max(heights) > min(heights)*2 or centers[0] > max(heights)*2.9 or
            any(gap > np.median(heights)*2.8 for gap in np.diff(centers))):
        raise RuntimeError('visual_ambiguous_spacing')
    return rows


_ocr_lock = threading.Lock()


@lru_cache(maxsize=1)
def _recognizer():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1).text_rec


def _recognize(image):
    rows = _rows(image)
    with _ocr_lock:
        results, _ = _recognizer()(rows)
    lines = []
    for text, score in results:
        word = text.replace(' ', '')
        if score < .9 or not re.fullmatch('[A-Za-z]{2,48}', word):
            raise RuntimeError('visual_uncertain_text')
        lines.append(word)
    if len(lines) != len(rows):
        raise RuntimeError('visual_incomplete')
    return lines


def read_lines(hwnd: int) -> list[str]:
    focus = _editor(hwnd)
    lines = _recognize(_crop(hwnd, focus))
    if _editor(hwnd) != focus:
        raise RuntimeError('visual_focus_lost')
    return lines


def _key(vk, flags=0, scan=0):
    return _Input(1, _Payload(keyboard=_Keyboard(vk, scan, flags)))


def _selection(index):
    # Ctrl+Home, Down x index, Shift+End.
    return ([_key(17), _key(36, 1), _key(36, 3), _key(17, 2)] +
            [_key(40, 1), _key(40, 3)] * index +
            [_key(16), _key(35, 1), _key(35, 3), _key(16, 2)])


def _send(events):
    buf = (_Input * len(events))(*events)
    if _user().SendInput(len(buf), buf, c.sizeof(_Input)) != len(buf):
        raise RuntimeError('visual_input_uncertain')


def replace_line(hwnd: int, index: int, value: str, valid: Callable[[], bool]) -> None:
    """Controller supplies a validated zero-based index and verifies post-state."""
    if not 0 <= index < 32 or not re.fullmatch('[A-Za-z]{2,48}', value):
        raise ValueError('visual_unsupported_edit')
    focus = _editor(hwnd)
    chars = [_key(0, flag, ord(ch)) for ch in value for flag in (4, 6)]
    for events in (_selection(index), chars):
        if not valid() or _editor(hwnd) != focus:
            raise RuntimeError('visual_stale_target')
        if any(_user().GetAsyncKeyState(key) & 0x8000 for key in (1, 2, 16, 17, 18, 91, 92)):
            raise RuntimeError('visual_user_input')
        _send(events)


def read_background(target):
    """Pixels only. Bound child identity/geometry is used for cropping and safety."""
    if not target.background_ready():
        raise RuntimeError('visual_background_stale')
    lines = _recognize(_crop(target.hwnd,target.control))
    if not target.background_ready():
        raise RuntimeError('visual_background_changed')
    return lines


def type_background(target, index, value, before, valid):
    """Direct key events only to a bound inactive synthetic editor, never SendInput."""
    from .native import message
    if not 0 <= index < len(before) <= 32 or not re.fullmatch('[A-Za-z]{2,48}',value):
        raise ValueError('visual_unsupported_edit')

    def send(op,key,flags):
        if not valid() or not target.background_ready():
            raise RuntimeError('visual_stale_target')
        if any(_user().GetAsyncKeyState(k)&0x8000 for k in (1,2,16,17,18,91,92)):
            raise RuntimeError('visual_user_input')
        message(target.control,op,key,flags)

    def press(key):
        flags = 1 | (int(_user().MapVirtualKeyW(key,0)) << 16) | (1<<24)
        send(0x100,key,flags)
        send(0x101,key,flags|0xc0000000)

    for _ in before:
        press(38)
    for _ in range(index):
        press(40)
    press(36)
    for _ in before[index]:
        press(46)
    for letter in value:
        send(0x102,ord(letter),1)
