"""Attach only to live Office objects. No file opens, saves, or application shutdown."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from desktop.office_native import validate, require, reject_link, local
from desktop.office_worker import PROG, sheet_op, ppt_op
from xy_catalog import COMMANDS


def excel_books():
    # Excel can publish a different instance in the ROT. Query its visible EXCEL7 panes.
    import ctypes as ct
    from ctypes import wintypes as wt
    from comtypes.automation import IDispatch
    import pythoncom
    import win32gui, win32process
    from win32com.client import Dispatch
    from desktop.native import windows
    get = ct.WinDLL('oleacc').AccessibleObjectFromWindow
    get.argtypes = [wt.HWND,wt.DWORD,ct.c_void_p,ct.c_void_p]
    get.restype = ct.c_long
    seen = set()
    for frame in windows():
        if win32gui.GetClassName(frame)!='XLMAIN':
            continue
        pid = win32process.GetWindowThreadProcessId(frame)[1]
        if pid in seen:
            continue
        for pane in windows(frame):
            if win32gui.GetClassName(pane)!='EXCEL7':
                continue
            ptr = ct.POINTER(IDispatch)()
            if get(pane,0xfffffff0,ct.byref(IDispatch._iid_),ct.byref(ptr))!=0 or not ptr:
                continue
            obj = pythoncom.ObjectFromAddress(ct.cast(ptr,ct.c_void_p).value,pythoncom.IID_IDispatch)
            app = Dispatch(obj).Application
            if 'microsoft' not in str(app.Name).lower():
                continue
            seen.add(pid)
            books = app.Workbooks
            for index in range(1,books.Count+1):
                yield books.Item(index)
            break


def documents(backend, pipe):
    if backend == 'libreoffice':
        import uno
        ctx = uno.getComponentContext()
        resolver = ctx.ServiceManager.createInstanceWithContext('com.sun.star.bridge.UnoUrlResolver',ctx)
        remote = resolver.resolve('uno:pipe,name='+pipe+';urp;StarOffice.ComponentContext')
        desk = remote.ServiceManager.createInstanceWithContext('com.sun.star.frame.Desktop',remote)
        items = desk.getComponents().createEnumeration()
        while items.hasMoreElements():
            doc = items.nextElement()
            for family,kind in [('sheet','sheet.SpreadsheetDocument'),('ppt','presentation.PresentationDocument')]:
                if doc.supportsService('com.sun.star.'+kind):
                    yield family, doc
        return
    import pythoncom
    from win32com.client import GetActiveObject
    for family, prog in PROG[backend].items():
        if family=='sheet' and backend=='microsoft':
            books = list(excel_books())
            if books:
                for book in books:
                    yield family,book
                continue
        try:
            app = GetActiveObject(prog)
        except pythoncom.com_error:
            continue
        # WPS can take over Office file associations and COM registration.
        vendor = str(app.Path).lower()
        if backend=='microsoft' and ('kingsoft' in vendor or 'wps' in vendor):
            continue
        items = app.Workbooks if family=='sheet' else app.Presentations
        for i in range(1,items.Count+1):
            yield family,items.Item(i)


def name_of(doc,uno):
    if uno:
        import uno as api
        url = doc.getURL()
        require(url.startswith('file:///'),'local document required')
        return Path(api.fileUrlToSystemPath(url))
    return Path(doc.FullName)


def reveal(doc,backend,family,op,p,path):
    from desktop.office_view import surface
    result = dict(located=False,foreground=False,maximized=False)
    try:
        if backend=='libreoffice':
            view = doc.getCurrentController()
            view.Frame.ContainerWindow.setFocus()
            if family=='sheet':
                tab = doc.Sheets.getByIndex(p['sheet']-1)
                view.setActiveSheet(tab)
                if 'range' in p:
                    view.select(tab.getCellRangeByName(p['range']))
            else:
                index = doc.DrawPages.Count-1 if op=='add-slide' else p['slide']-1
                view.setCurrentPage(doc.DrawPages.getByIndex(index))
        else:
            window = doc.Windows.Item(1)
            window.Activate()
            if family=='sheet':
                tab = doc.Worksheets.Item(p['sheet'])
                tab.Activate()
                if 'range' in p:
                    tab.Range(p['range']).Select()
            else:
                window.View.GotoSlide(doc.Slides.Count if op=='add-slide' else p['slide'])
        result['located']=True
    except Exception:
        pass
    try:
        result.update(surface(path,backend,doc))
    except Exception:
        pass
    return result


class Session:
    def __init__(self,root,backend,items):
        self.root, self.backend = root, backend
        self.uno = backend=='libreoffice'
        self.docs, self.selected = {}, {}
        for family,doc in items:
            try:
                path = name_of(doc,self.uno)
                if path.suffix.lower()!=dict(sheet='.xlsx',ppt='.pptx')[family]:
                    continue
                rel = str(path.relative_to(root))
                if not local(root,rel).is_file():
                    continue
            except (ValueError,OSError):
                continue
            self.docs[str(len(self.docs)+1)] = (family,rel,doc)
        for family in ('sheet','ppt'):
            keys = [k for k,v in self.docs.items() if v[0]==family]
            if len(keys)==1:
                self.selected[family] = keys[0]

    def check(self,key):
        require(key in self.docs,'unknown session')
        family,rel,doc = self.docs[key]
        path = local(self.root,rel)
        require(path.is_file() and name_of(doc,self.uno)==path,'document changed')
        # Keep the original reference even after focus switches. Never reacquire by name.
        if self.uno:
            require(doc.getCurrentController() is not None,'closed')
        else:
            require(doc.Windows.Count>0,'closed')
        return family,doc

    def listing(self):
        rows = []
        for key,(family,rel,_) in self.docs.items():
            try:
                self.check(key)
                state='connected'
            except Exception:
                state='stale'
            rows.append(dict(id=key,family=family,file=rel,state=state,selected=self.selected.get(family)==key))
        return dict(status='observed',backend=self.backend,sessions=rows)

    def apply(self,cmd):
        require(isinstance(cmd,dict),'JSON object required')
        p = dict(cmd)
        op = p.pop('op')
        if op=='list':
            return self.listing()
        if op=='use':
            key = str(p['id'])
            family,_ = self.check(key)
            self.selected[family] = key
            return self.listing()
        family = p.pop('family',None)
        candidates = [f for f in ('sheet','ppt') if 'office.'+f+'.native.'+op in COMMANDS]
        if family is None and len(candidates)==1:
            family=candidates[0]
        if family is None:
            available = [f for f in candidates if any(v[0]==f for v in self.docs.values())]
            if len(available)==1:
                family = available[0]
        require(family in candidates,'specify family sheet or ppt and a native op')
        key = self.selected.get(family)
        if key is None:
            return dict(self.listing(),status='blocked',reason='choose_session')
        spec = COMMANDS['office.'+family+'.native.'+op]
        opts = set(spec.options)-{'root','backend','visible?','src','dst'}
        require({o for o in opts if not o.endswith('?')}<=p.keys()<={o.rstrip('?') for o in opts},'invalid options')
        if op=='write' and isinstance(p.get('values'),list):
            p['values']=json.dumps(p['values'])
        validate(family,op,p)
        try:
            _,doc = self.check(key)
        except Exception:
            return dict(status='blocked',reason='stale_session',id=key)
        call = sheet_op if family=='sheet' else ppt_op
        if op=='read':
            return dict(status='observed',id=key,data=call(doc,op,p,self.uno))
        readonly = doc.isReadonly() if self.uno else doc.ReadOnly
        if readonly:
            return dict(status='blocked',reason='read_only',id=key)
        result = dict(status='unverified',id=key)
        try:
            call(doc,op,p,self.uno)
            self.check(key)
            if op=='write':
                data = call(doc,'read',p,self.uno)
                if [list(row) for row in data]==p['values']:
                    result['status']='verified'
            elif op=='text':
                data = call(doc,'read',p,self.uno)
                if [s['text'] for s in data if s['name']==p['shape']]==[p['text']]:
                    result['status']='verified'
            else:
                result['status']='requested'
        except Exception as exc:
            result.update(reason=type(exc).__name__,retry=False)
        if 'reason' not in result:
            result.update(reveal(doc,self.backend,family,op,p,self.root/self.docs[key][1]))
        return result


def serve(root,backend,pipe):
    session = Session(root,backend,documents(backend,pipe))
    print(json.dumps(session.listing()),flush=True)
    for line in sys.stdin.buffer:
        start = time.perf_counter()
        try:
            cmd = json.loads(line)
            if cmd=={'op':'exit'}:
                break
            reply = session.apply(cmd)
            reply['ms'] = round((time.perf_counter()-start)*1000,2)
            print(json.dumps(reply,allow_nan=False),flush=True)
        except Exception as exc:
            print(json.dumps(dict(status='error',reason=type(exc).__name__)),flush=True)


def start(root,backend,pipe=''):
    reject_link(Path(root))
    root = Path(root).resolve(strict=True)
    require(root.is_dir() and backend in (*PROG,'libreoffice'),'invalid root or backend')
    if backend=='libreoffice':
        require(re.fullmatch(r'[a-zA-Z0-9_-]{1,96}',pipe),'existing local UNO --pipe required')
        exe = Path(os.environ['ProgramFiles'])/'LibreOffice/program/python.exe'
        code = subprocess.call([str(exe),'-B',str(Path(__file__).resolve()),str(root),pipe])
        if code:
            return dict(status='blocked',reason='UNO connection failed')
    else:
        require(not pipe,'pipe only for UNO')
        import pythoncom
        pythoncom.CoInitialize()
        try:
            serve(root,backend,pipe)
        finally:
            pythoncom.CoUninitialize()
    return dict(status='ok',disconnected=True)


if __name__=='__main__':
    serve(Path(sys.argv[1]),'libreoffice',sys.argv[2])
