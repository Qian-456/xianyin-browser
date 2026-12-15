"""One cancellable task. Discovery may fall back; an attempted write never does."""
from dataclasses import dataclass, field
from time import monotonic, sleep
from typing import Callable
from . import native
from .learning import Workflow

MODES = {"混合": "hybrid", "视觉": "visual", "纯视觉": "visual", "学习": "learning"}


@dataclass(frozen=True)
class Action:
    mode: str
    index: int | None = None
    value: str | None = None
    background: bool = False

    @property
    def intent(self):
        return 'inspect' if self.index is None else 'replace_line'


@dataclass
class Result:
    status: str = "blocked"
    channel: str = ""
    reused: bool = False
    elapsed_ms: float = 0
    events: list = field(default_factory=list)
    lines: tuple = field(default=(), repr=False)
    error: str = ""


def execute(target, action: Action, cancelled: Callable[[],bool], store=None, version="unknown"):
    start = monotonic()
    result = Result()
    attempted = False
    def event(label):
        result.events.append((label, round(1000*(monotonic()-start),2)))
    def valid():
        if cancelled() or monotonic()-start >= 25:
            return False
        return target.background_ready() if action.background else target.foreground()
    def guard():
        if not valid():
            raise RuntimeError('stale')
    try:
        if action.mode not in MODES.values() or native.cls(target.hwnd)!='Notepad':
            raise ValueError("unsupported target")
        if action.mode!='learning':
            store = None
        app = 'notepad.background' if action.background else 'notepad.exe'
        key = (app, version, 'local', action.intent)
        learned = store.plan(*key) if store else None
        result.reused = bool(learned)
        routes = ('visual',) if action.mode=='visual' else ('win32','uia','visual')
        if action.background:
            routes = ('visual',) if action.mode=='visual' else ('win32',)
            if learned and learned.channels!=routes:
                learned = None
                result.reused = False
        plan = learned or Workflow(action.intent, routes)
        bulk = action.mode=='hybrid' and action.background and action.index is not None
        if bulk and action.value and '\n' in action.value:
            if not 0 <= action.index or any(c in action.value for c in '\r\0'):
                raise ValueError('invalid text')
            steps = (('observe',),('replace_line',action.index,action.value),('verify',))
        else:
            steps = plan.bind(action.index,action.value)
        if action.index is not None and (not action.value or len(action.value)>32000):
            raise ValueError("invalid text")
        event("replay" if learned else "plan")
        guard()
        for route in dict.fromkeys((*plan.channels,*routes)):
            if route not in routes or (route=='uia' and action.index is not None):
                continue
            guard()
            event("observe."+route)
            try:
                if route=='win32':
                    adapter = native
                elif route=='uia':
                    from . import uia as adapter
                else:
                    from . import visual as adapter
                def observe():
                    if route=='visual' and action.background:
                        return adapter.read_background(target)
                    return adapter.read_lines(target.hwnd)
                lines = observe()
                if not lines:
                    raise RuntimeError('empty')
                result.channel = route
                break
            except (RuntimeError, OSError, ImportError) as exc:
                event(str(exc) if str(exc).startswith('visual_') else 'unavailable.'+type(exc).__name__)
                if learned and route in learned.channels and valid():
                    store.invalidate(*key)
                    result.reused = False
        else:
            raise RuntimeError("no adapter")
        guard()
        if len(steps)>1:
            _, index, value = steps[1]
            if index>=len(lines):
                raise ValueError('line not found')
            expected = lines.copy()
            expected[index:index+1] = value.split('\n')
            if len('\r\n'.join(expected).encode('utf-16-le'))>524288:
                raise ValueError('too large')
            if expected!=lines:
                if route=='visual':
                    import re
                    if not re.fullmatch('[A-Za-z]{2,48}',value):
                        raise ValueError('visual edit requires ASCII words')
                    if observe()!=lines:
                        raise RuntimeError('changed')
                guard()
                event("apply")
                attempted = True
                if route=='win32':
                    native.replace_line(target.hwnd,index,value,lines,valid)
                elif action.background:
                    adapter.type_background(target,index,value,lines,valid)
                else:
                    adapter.replace_line(target.hwnd,index,value,valid)
                guard()
                lines = observe()
                # A compositor may deliver the previous frame. Retry observation only.
                if route=='visual' and lines!=expected:
                    guard()
                    sleep(.016)
                    guard()
                    lines = observe()
                if lines!=expected:
                    raise RuntimeError("postcondition")
            else:
                event('already_applied')
        guard()
        event('verify')
        result.status = 'verified'
        result.lines = tuple(lines)
        if store:
            try:
                store.record(*key,(route,),1000*(monotonic()-start))
            except Exception:
                event("memory_unavailable")
    except Exception as exc:
        result.status = 'uncertain' if attempted else ('cancelled' if cancelled() else 'blocked')
        result.error = type(exc).__name__
        event(result.status)
    result.elapsed_ms = round(1000*(monotonic()-start),2)
    return result
