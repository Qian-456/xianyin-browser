"""Discover local, documented entry points. Never execute registry command strings."""
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
import subprocess
import time
import winreg

from . import costs
from .features import APPS
from .feature_run import browser_path,PAGES
from .launcher import app_args,desktop_dirs
from .app_launch import shortcut

LAUNCHERS = {'WPS':'ksolaunch.exe','LibreOffice':'soffice.exe','豆包':'doubao.dll.helper.exe'}
COM_APPS = {'文字':'kwps.Application','表格':'ket.Application','演示':'kwpp.Application'}
OFFICE_FLAGS = {'文字':'writer','表格':'calc','演示':'impress'}
# Unknown handlers may be inventoried but cannot become commands.
SAMPLES = {'.md','.zip','.html','.odt','.ods','.docx','.xlsx','.pptx'}
SAFE_TYPES = SAMPLES | {'.odp','.pdf','.rtf','.csv','.rar','.7z','.doc','.xls','.ppt','.htm','.txt'}


@dataclass(frozen=True)
class Capability:
    backend: str
    name: str
    access: str
    evidence: str


@dataclass(frozen=True)
class Manifest:
    app: str
    executable: Path | None
    actions: tuple[Capability,...]
    protocols: tuple[str,...]
    extensions: tuple[str,...]
    issues: tuple[str,...]

    def get(self,name):
        return next((a for a in self.actions if a.name==name),None)


@contextmanager
def apartment():
    import pythoncom
    pythoncom.CoInitialize()
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


def installed(app):
    """Resolve shortcuts only as data. A delegated link does not own the handler."""
    if not APPS[app]:
        return None
    exe = browser_path(app)
    if app=='LibreOffice':
        exe = Path(app_args(app.casefold())[0])
    if not exe:
        link = shortcut(app,desktop_dirs())
        if not link:
            return None
        from win32com.client import Dispatch
        with apartment():
            exe = Path(Dispatch('WScript.Shell').CreateShortcut(str(link)).TargetPath)
    names = (*APPS[app],LAUNCHERS.get(app))
    if (exe.is_absolute() and not str(exe).startswith('\\') and exe.is_file()
            and exe.name.casefold() in names):
        return exe
    return None


def reg(path,key=''):
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,path) as k:
            return winreg.QueryValueEx(k,key)[0]
    except OSError:
        return None


def command_exe(s):
    if not isinstance(s,str):
        return None
    match = re.match(r'^\s*(?:"([^"]+\.exe)"|([a-z]:\\.*?\.exe))(?:\s|$)',s,re.I)
    if match:
        path = Path(match[1] or match[2])
        if path.is_absolute() and not str(path).startswith('\\'):
            return path


def handler(key):
    return command_exe(reg(key+r'\shell\open\command'))


@lru_cache(maxsize=2)
def bindings(generation):
    urls,files = {},{}
    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,'') as root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            try:
                name = winreg.EnumKey(root,i)
            except OSError:
                continue
            if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9+.-]{1,40}',name):
                continue
            if reg(name,'URL Protocol') is not None and (exe:=handler(name)):
                urls.setdefault(exe,set()).add(name.casefold())
    for ext in SAFE_TYPES:
        classes = {reg(ext)}
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,ext+r'\OpenWithProgids') as k:
                for i in range(winreg.QueryInfoKey(k)[1]):
                    classes.add(winreg.EnumValue(k,i)[0])
        except OSError:
            pass
        for name in classes:
            if name and (exe:=handler(name)):
                files.setdefault(exe,set()).add(ext)
    return urls,files


def office_flags(exe):
    if exe!=Path(app_args('libreoffice')[0]):
        return set()
    cli = exe.with_suffix('.com')
    if not cli.is_file():
        return set()
    result = subprocess.run([str(cli),'--help'],capture_output=True,timeout=12,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError('help failed')
    return set(re.findall(r'--([a-z-]+)',result.stdout.decode('utf8','ignore')))


def version(exe):
    import win32api
    info = win32api.GetFileVersionInfo(str(exe),'\\')
    parts = [info[k] for k in ('FileVersionMS','FileVersionLS')]
    return '.'.join(str(n) for p in parts for n in (p>>16,p&65535))


@lru_cache(maxsize=48)
def compile_manifest(app,exe,stamp,generation):
    commands = {}
    issues = []
    def add(backend,key,access,evidence):
        if key in commands:
            raise ValueError('duplicate command')
        commands[key] = Capability(backend,key,access,evidence)
    if not exe:
        return Manifest(app,None,(),(),(),('delegated' if not APPS[app] else 'unavailable',))
    try:
        with costs.step('file_metadata'):
            if version(exe):
                add('metadata','版本','read','version-resource')
    except Exception:
        issues.append('metadata')
    urls,types = (),()
    try:
        with costs.step('associations'):
            schemes,extensions = bindings(generation)
            urls = tuple(sorted(schemes.get(exe,())))
            types = tuple(sorted(extensions.get(exe,())))
    except OSError:
        issues.append('registry')
    for suffix in sorted(set(types)&SAMPLES):
        add('file','打开'+suffix,'open','registered-class')
    if app=='WPS':
        with costs.step('com_classes'):
            for kind,prog in COM_APPS.items():
                if reg(prog+r'\CLSID'):
                    add('com','新建'+kind,'create','registered-com')
    if app=='LibreOffice':
        try:
            with costs.step('cli_help'):
                flags = office_flags(exe)
            for kind,flag in OFFICE_FLAGS.items():
                if flag in flags:
                    add('cli','新建'+kind,'create','cli-help')
            if {'headless','convert-to','outdir'}<=flags:
                for suffix in ('docx','xlsx','pdf'):
                    add('convert','导出'+suffix,'create','cli-help')
        except (OSError,RuntimeError,subprocess.TimeoutExpired):
            issues.append('cli')
    if browser_path(app)==exe:
        for feature in PAGES:
            add('page',feature,'open','built-in-route')
    return Manifest(app,exe,tuple(commands.values()),urls,types,tuple(issues))


@costs.timed('discover_interfaces')
def discover(app,refresh=False):
    if refresh:
        bindings.cache_clear()
        compile_manifest.cache_clear()
    exe = installed(app)
    stamp = None
    if exe:
        stat = exe.stat()
        stamp = stat.st_size,stat.st_mtime_ns
    return compile_manifest(app,exe,stamp,int(time.monotonic()//300))


def query(req):
    m = discover(req.app)
    if not m.executable:
        return ['launcher' if 'delegated' in m.issues else 'absent']
    if req.feature=='版本':
        if not m.get('版本'):
            return ['unsupported']
        with costs.step('version_resource'):
            return ['version',version(m.executable)]
    names = [item.name for item in m.actions if item.backend!='metadata']
    from .feature_run import switch_target
    from .platform_actions import supported
    available = supported(switch_target(req.app)[0])
    return ['interfaces','、'.join(names) or '未发现业务命令',len(m.protocols),len(m.extensions),
            '、'.join(available) or '无可核实窗口操作']
