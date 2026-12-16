"""Close a single browser tab only. Never fall back to closing its window."""
from dataclasses import dataclass
import re
import time
from . import costs


@dataclass(frozen=True)
class CloseTab:
    app: str
    title: str = ''
    number: int = 0


def parse(text):
    s = re.sub(r'^(?:桌面\s*)?(?:请)?(?:帮我)?(?:关闭|关掉)\s*', '', text.strip(' 。！!'), count=1)
    if s == text.strip(' 。！!'):
        return None
    m = re.fullmatch(r'(?:(弦音|Chrome|谷歌浏览器|Edge)\s*(?:里|中)?的?\s*)?'
                     r'(?:(当前|这个|这|本)|第\s*([1-9]\d{0,2})\s*个?|'
                     r'标题为\s*(.{1,180}?)\s*的)?(?:标签页|页面|网页|页)',s,re.I)
    if not m or (not any(m.groups()[1:]) and not s.endswith('标签页')):
        return None
    app = {'谷歌浏览器':'Chrome','chrome':'Chrome','edge':'Edge'}.get((m[1] or '').casefold(),'弦音')
    title = (m[4] or '').strip().strip('“”"')
    if m[4] and not title:
        return None
    return CloseTab(app,title,int(m[3] or 0))


@dataclass(frozen=True)
class Tab:
    key: object
    title: str
    active: bool
    window: int
    number: int
    last: bool


def matches(cmd, tabs):
    if cmd.title:
        return [t for t in tabs if t.title == cmd.title]
    if cmd.number:
        return [t for t in tabs if t.number == cmd.number]
    return [t for t in tabs if t.active]


def internal(pages):
    count = pages.strip.count()
    tabs = []
    for i in range(count):
        v = pages.stack.widget(i)
        tabs.append(Tab((v,v.url().toString()),v.title(),i==pages.strip.currentIndex(),1,i+1,count==1))
    return tabs


def external(app, scope=None):
    """Keep the browser's native tab strip separate from page-provided tabs."""
    from pywinauto import Desktop
    from . import closing
    tabs = {}
    for window in closing.candidates(app):
        if scope is not None and window.hwnd != scope:
            continue
        root = Desktop(backend='uia').window(handle=window.hwnd).wrapper_object()
        found = []
        for elem in root.descendants(control_type='TabItem'):
            parent = elem.parent()
            for _ in range(18):
                if parent is None or parent.element_info.control_type == 'Document':
                    break
                if parent.handle == window.hwnd and parent.element_info.control_type == 'Window':
                    found.append(elem)
                    break
                parent = parent.parent()
        if not found or sum(bool(e.is_selected()) for e in found) != 1:
            continue
        for i,elem in enumerate(found,1):
            rid = elem.element_info.runtime_id
            if not rid:
                continue
            key = (window.hwnd,window.pid,tuple(rid))
            tab = Tab(key,elem.window_text(),bool(elem.is_selected()),window.hwnd,i,len(found)==1)
            tabs[tab] = elem
    return tabs


def close_external(app, target, stopped):
    import pythoncom
    from . import native
    pythoncom.CoInitialize()
    try:
        with costs.step('recheck_tab'):
            current = external(app,target.window)
            node = current.get(target)
            if node is None or stopped():
                costs.status('blocked')
                return '标签已变化或操作已取消，未关闭。'
            buttons = [e for e in node.children(control_type='Button')
                       if e.window_text() in ('关闭','关闭标签页','Close','Close tab') and e.is_enabled()]
            if len(buttons)!=1 or native.pid(target.window)!=target.key[1] or stopped():
                costs.status('blocked')
                return '没有唯一可用的标签关闭按钮，未操作窗口。'
        with costs.step('close_one_tab'):
            buttons[0].invoke()
            costs.status('requested')
        with costs.step('verify_tab',tool=False):
            until = time.monotonic()+2
            others = {t.key for t in current if t!=target}
            while not stopped() and time.monotonic()<until:
                if not native.u.IsWindow(target.window):
                    if target.last:
                        costs.status('verified')
                        return '最后一个标签页及其窗口已关闭。'
                    break
                after = external(app,target.window)
                keys = {t.key for t in after}
                if others and keys==others and len(after)==len(current)-1:
                    costs.status('verified')
                    return '已核实只关闭了所选标签页。'
                time.sleep(.06)
        return '已请求关闭所选标签页，请核对浏览器提示。'
    finally:
        pythoncom.CoUninitialize()
