"""Only surface a unique document window, never send global keys."""
from . import native
from .feature_run import process_name


def document_window(path,backend):
    names = {'microsoft':{'excel.exe','powerpnt.exe'},'wps':{'wps.exe','et.exe','wpp.exe'},
             'libreoffice':{'soffice.bin'}}[backend]
    matches = []
    for h in native.windows():
        title = native.title(h).lstrip('*').casefold()
        if not any(title==s or title.startswith((s+' -',s+'*',s+' [',s+' —'))
                   for s in (path.name.casefold(),path.stem.casefold())):
            continue
        if process_name(h) in names:
            matches.append(h)
    return matches[0] if len(matches)==1 else None


def surface(path,backend,doc):
    state = dict(maximized=False,foreground=False)
    u = native.u
    h = None
    if backend=='wps' and path.suffix.lower()=='.xlsx':
        try:
            pane = int(doc.Windows.Item(1).Hwnd)
            frame = u.GetAncestor(pane,2)
            if (u.IsWindowVisible(pane) and process_name(pane)=='et.exe'
                    and process_name(frame) in ('wps.exe','et.exe')
                    and path.stem.casefold() in native.title(pane).casefold()):
                h = frame
        except Exception:
            pass
    if not h:
        h = document_window(path,backend)
    if h and u.IsWindowEnabled(h):
        if not u.IsZoomed(h) or u.IsIconic(h):
            u.ShowWindow(h,3)  # SW_MAXIMIZE, keep the editing toolbar
        if u.GetForegroundWindow()!=h:
            u.SetForegroundWindow(h)
        state.update(maximized=bool(u.IsZoomed(h) and not u.IsIconic(h)),
                     foreground=u.GetForegroundWindow()==h and not u.IsIconic(h))
    return state
