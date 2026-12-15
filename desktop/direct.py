"""Typed local calls. No shell, no arbitrary protocol arguments, no file overwrites."""
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile
from xml.etree import ElementTree
from . import costs
from .interfaces import discover,OFFICE_FLAGS,COM_APPS
from .feature_run import PAGES

INPUTS = {'docx':('.odt',),'xlsx':('.ods',),'pdf':('.odt','.ods','.odp','.pptx','.docx','.xlsx')}


def require(app,name,backend):
    m = discover(app)
    item = m.get(name)
    if item is None or item.backend!=backend:
        raise ValueError('unsupported')
    return m


def source_file(src,suffixes):
    path = Path(src)
    if (not path.is_absolute() or str(path).startswith('\\') or not path.is_file()
            or path.is_symlink() or path.suffix.casefold() not in suffixes):
        raise ValueError('input')
    return path


def launch_file(app,src):
    ext = Path(src).suffix.casefold()
    exe = require(app,'打开'+ext,'file').executable
    path = source_file(src,{ext})
    with costs.step('file_open'):
        return subprocess.Popen([str(exe),str(path)])


def page_url(app,name):
    page = PAGES[name]
    if app=='Edge' and page=='bookmarks':
        page = 'favorites'
    return app.lower()+'://'+page+'/'


def new_office(app,kind,profile=None):
    exe = require(app,'新建'+kind,'cli').executable
    args = [str(exe)]
    if profile:
        args.extend(['-env:UserInstallation='+profile.as_uri(),'--norestore','--nologo','--nofirststartwizard'])
    with costs.step('office_start'):
        return subprocess.Popen([*args,'--'+OFFICE_FLAGS[kind]])


class OfficeSession:
    """One COM apartment per desktop worker. No user document is cached."""
    def __init__(self):
        self.apps = {}
        self.owner = None

    def connect(self,kind):
        from threading import get_ident
        import pythoncom
        from win32com.client import DispatchEx
        if self.owner is None:
            pythoncom.CoInitialize()
            self.owner = get_ident()
        if self.owner!=get_ident():
            raise RuntimeError('wrong apartment')
        prog = COM_APPS[kind]
        app = self.apps.get(prog)
        if app is not None:
            try:
                with costs.step('check_connection'):
                    if app.Version:
                        return app
            except Exception:
                pass
            self.apps.pop(prog,None)
        with costs.step('connect_com'):
            self.apps[prog] = DispatchEx(prog)
        return self.apps[prog]

    def create(self,kind,visible=False,stop=lambda:False):
        require('WPS','新建'+kind,'com')
        app = self.connect(kind)
        if stop():
            return app,None
        if visible:
            app.Visible = True
        with costs.step('new_document'):
            group = getattr(app,{'文字':'Documents','表格':'Workbooks','演示':'Presentations'}[kind])
            before = group.Count
            if stop():
                return app,None
            doc = group.Add()
            if not doc or group.Count!=before+1:
                raise RuntimeError('count')
        return app,doc

    def close(self):
        if self.owner is not None:
            from threading import get_ident
            import pythoncom
            if self.owner!=get_ident():
                raise RuntimeError('wrong apartment')
            self.apps.clear()
            pythoncom.CoUninitialize()
            self.owner = None


def valid_export(path,ext):
    if not path.is_file() or path.stat().st_size<100:
        return False
    if ext=='pdf':
        with path.open('rb') as f:
            if f.read(5)!=b'%PDF-':
                return False
            f.seek(-100,2)
            return b'%%EOF' in f.read()
    part = {'docx':'word/document.xml','xlsx':'xl/worksheets/sheet1.xml'}[ext]
    with ZipFile(path) as z:
        if z.testzip() or part not in z.namelist():
            return False
        return ElementTree.fromstring(z.read(part)).tag.endswith('document' if ext=='docx' else 'worksheet')


def convert(src,dest,stop=lambda:False):
    dest = Path(dest)
    fmt = dest.suffix.lower().lstrip('.')
    if fmt not in INPUTS or not dest.is_absolute() or str(dest).startswith('\\') or dest.exists():
        raise ValueError('destination')
    path = source_file(src,INPUTS[fmt])
    exe = require('LibreOffice','导出'+fmt,'convert').executable.with_suffix('.com')
    if stop():
        return False
    with tempfile.TemporaryDirectory(prefix='xy-export-',ignore_cleanup_errors=True) as t:
        root = Path(t)
        args = [str(exe),'-env:UserInstallation='+(root/'profile').as_uri(),
                '--headless','--norestore','--convert-to',fmt,'--outdir',t,str(path)]
        with costs.step('convert_cli'):
            run = subprocess.run(args,capture_output=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
        output = root/(path.stem+'.'+fmt)
        with costs.step('validate_output',tool=False):
            if run.returncode!=0 or not valid_export(output,fmt) or stop():
                return False
        with costs.step('save_copy'):
            with output.open('rb') as f, dest.open('xb') as out:
                shutil.copyfileobj(f,out)
        return valid_export(dest,fmt)
