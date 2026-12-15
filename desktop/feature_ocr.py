"""Offline text recognition for unnamed buttons. Cache pixels only by digest."""
from functools import lru_cache
import hashlib
import os
from pathlib import Path

from .features import LABELS

VERSION = 'rapidocr-v1'
MAX_BUTTONS = 32


def digest(tile,scope=''):
    raw = str((VERSION,scope,tile.mode,tile.size)).encode('utf8')+tile.tobytes()
    return hashlib.sha256(raw).hexdigest()


@lru_cache(maxsize=1)
def library():
    path = Path(os.environ['LOCALAPPDATA'])/'XYBasicTrial'/'visual'/VERSION
    return path


def load(key):
    try:
        val = (library()/key).read_text('utf8')
        if val in LABELS or val=='':
            return val
    except (OSError,UnicodeError):
        pass
    return None


def save(key,value):
    if value and value not in LABELS:
        return
    try:
        library().mkdir(parents=True,exist_ok=True)
        target = library()/key
        temp = target.with_suffix('.'+str(os.getpid()))
        temp.write_text(value,'utf8')
        temp.replace(target)
    except OSError:
        pass


def recognize(tiles,classify):
    from .visual import _recognizer
    import numpy as np
    rows = [np.ascontiguousarray(np.asarray(t.convert('RGB'))[:,:,::-1]) for t in tiles]
    results,_ = _recognizer()(rows)
    if len(results)!=len(rows):
        raise RuntimeError('incomplete')
    return [classify(50000,text) if score>=.97 else None for text,score in results]


def resolve(tiles,classify,scope=''):
    keys = [digest(t,scope) for t in tiles]
    matches = {key:load(key) for key in keys}
    needed = {key:t for key,t in zip(keys,tiles) if matches[key] is None}
    if needed:
        predictions = recognize(list(needed.values()),classify)
        for key,val in zip(needed,predictions):
            matches[key] = val or ''
            save(key,matches[key])
    return [matches[k] for k in keys],len(needed)


def observe(h,nodes,classify):
    import ctypes as c
    from ctypes import wintypes as w
    from .visual import _frame
    from . import native
    rect = w.RECT()
    if not native.u.GetWindowRect(h,c.byref(rect)):
        return [],0,0
    frame = _frame(h)
    width,height = frame.size
    if (width,height)!=(rect.right-rect.left,rect.bottom-rect.top):
        return [],0,0
    kept,tiles = [],[]
    if len(nodes)>MAX_BUTTONS:
        return [],0,0
    for node in nodes:
        if node.CurrentIsOffscreen or node.CurrentIsPassword or node.CurrentName:
            continue
        r = node.CurrentBoundingRectangle
        x,y = r.left-rect.left,r.top-rect.top
        dx,dy = r.right-r.left,r.bottom-r.top
        if not (0<=x<=width-dx and 0<=y<=height-dy and 30<=dx<=240 and 14<=dy<=70):
            continue
        if native.u.GetAncestor(native.u.WindowFromPoint(w.POINT(r.left+dx//2,r.top+dy//2)),2)!=h:
            continue
        tiles.append(frame.crop((x,y,x+dx,y+dy)))
        kept.append(node)
    from .feature_run import process_name
    scope = (os.environ.get('XY_OCR_SCOPE','interactive'),process_name(h))
    keys,cold = resolve(tiles,classify,scope)
    return [(k,n) for k,n in zip(keys,kept) if k],len(tiles),cold
