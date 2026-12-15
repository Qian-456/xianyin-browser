"""One Writer instance per assistant. All COM calls stay on the desktop worker."""
from pathlib import Path
import time
from . import native,costs


def writer_windows():
    return {h for h in native.windows() if native.cls(h)=='OpusApp' and 'WPS' in native.title(h)}


def visible_root(doc):
    h = native.u.GetAncestor(int(doc.ActiveWindow.Hwnd),2)
    if not h or not native.u.IsWindowVisible(h) or native.cls(h)!='OpusApp':
        raise RuntimeError('window')
    return h


def ready_window(doc,stop):
    # During a tab switch WPS can expose the COM object before it has a HWND.
    deadline = time.monotonic()+3
    while not stop():
        try:
            return visible_root(doc)
        except Exception:
            if time.monotonic()>=deadline:
                raise
            time.sleep(.04)
    raise RuntimeError('stopped')


def show(h):
    if native.u.IsIconic(h):
        native.u.ShowWindow(h,9)
    u = native.u
    if u.SetForegroundWindow(h) or u.GetForegroundWindow()==h:
        return
    # Windows may withhold keyboard focus. Raise only our own document window
    # without activating it, and immediately return it to the ordinary layer.
    from ctypes import c_int,wintypes as w
    from .app_launch import exposed
    if exposed(h) or u.GetWindowLongW(h,-20)&8:
        return
    u.SetWindowPos.argtypes = [w.HWND,w.HWND,c_int,c_int,c_int,c_int,w.UINT]
    flags = 0x0013  # SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
    if u.SetWindowPos(h,-1,0,0,0,0,flags):
        u.SetWindowPos(h,-2,0,0,0,0,flags)


@costs.timed('read_back')
def body(doc):
    return doc.Content.Text.removesuffix('\r')


@costs.timed('verify_file')
def check_docx(path,expected):
    from zipfile import ZipFile
    from xml.etree import ElementTree as ET
    ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    with ZipFile(path) as package:
        root = ET.fromstring(package.read('word/document.xml'))
    paragraphs = []
    for p in root.iter(ns+'p'):
        paragraphs.append(''.join((n.text or '') if n.tag==ns+'t' else '\t' if n.tag==ns+'tab' else ''
                                  for n in p.iter()))
    return '\r'.join(paragraphs)==expected


class Writer:
    def __init__(self):
        self.app = self.doc = None
        self.hwnd = None
        self.expected = ''
        self.com = None

    def release(self):
        # Never quit WPS or discard any documents when the assistant exits.
        self.doc = self.app = None
        if self.com is not None:
            self.com.CoUninitialize()
            self.com = None

    @costs.timed('writer_launch')
    def launch(self,stop):
        if self.app is not None:
            try:
                if self.app.Visible and self.hwnd and native.u.IsWindow(self.hwnd) and native.cls(self.hwnd)=='OpusApp':
                    show(self.hwnd)
                    return True
            except Exception:
                pass
            self.doc = self.app = None
        import pythoncom
        from win32com.client import DispatchEx
        if not self.com:
            pythoncom.CoInitialize()
            self.com = pythoncom
        before = writer_windows()
        self.app = DispatchEx('kwps.Application')
        self.app.Visible = True
        self.hwnd = None
        until = time.monotonic()+5
        while not stop() and time.monotonic()<until:
            added = writer_windows()-before
            if len(added)==1:
                self.hwnd = added.pop()
                show(self.hwnd)
                return True
            time.sleep(.05)
        return False

    def run(self,plan,folder,stop):
        try:
            return self.execute(plan,folder,stop)
        except ImportError:
            return '请先安装弦音的 Windows 依赖 pywin32。'
        except Exception:
            return 'WPS 操作未核实。请检查文字窗口、弹窗及文档，未自动重试。'

    def execute(self,plan,folder,stop):
        if stop():
            return '已停止。'
        dest = folder/(plan.save+'.docx') if plan.save else None
        if dest and (dest.exists() or dest.is_symlink()):
            return '已有同名文件，未执行。请换一个文件名。'
        if plan.launch or plan.create:
            if not self.launch(stop):
                return '未确认 WPS 文字窗口，已停止。'
        if not (plan.create or plan.text or dest):
            return '已打开 WPS 文字。接下来可以说「新建一个空白文档」。'
        if stop():
            return '已停止。'
        steps = []
        if plan.create:
            with costs.step('new_document'):
                self.doc = self.app.Documents.Add()
            self.expected = ''
            steps.append('新建文档')
        doc = self.doc
        if doc is None:
            return '请先新建文档。我只会操作本次由弦音新建的文档。'
        self.hwnd = ready_window(doc,stop)
        if body(doc)!=self.expected:
            return '文档内容已变化，已停止。请先核对原文或新建文档。'
        if self.expected and plan.text and not plan.append:
            return '文档已有内容。要保留原文，请说「追加一行“…”」，也可以新建文档。'
        if stop():
            return '已停止。'
        doc.Activate()
        show(self.hwnd)
        if plan.text:
            if stop():
                return '已停止。'
            start = time.perf_counter()
            value = plan.text.replace('\r\n','\r').replace('\n','\r')
            content = self.expected+('\r' if self.expected else '')+value
            end = doc.Content.End-1
            with costs.step('insert_text'):
                doc.Range(end,end).InsertAfter(content[len(self.expected):])
            if body(doc)!=content:
                return '写入后回读不一致，已停止。请检查文档，未重复输入。'
            self.expected = content
            elapsed = round((time.perf_counter()-start)*1000)
            steps.append(('追加' if plan.append else '写入')+f' {len(value)} 字并核对（{elapsed} ms）')
        if dest:
            if stop():
                return '已停止。'
            folder.mkdir(parents=True,exist_ok=True)
            if dest.exists() or dest.is_symlink() or body(doc)!=self.expected:
                return '目标或内容发生变化，未另存。'
            with costs.step('save_as'):
                doc.SaveAs(str(dest),12)
            if not doc.Saved or Path(doc.FullName)!=dest or not check_docx(dest,self.expected):
                return '另存后未通过正文核验，请检查文件。'
            steps.append('已保存并核对正文\n'+str(dest))
        if ready_window(doc,stop)!=self.hwnd:
            return '窗口发生变化，操作结果请在 WPS 中核对。'
        return 'WPS 文字 · '+' → '.join(steps)+('' if dest else '。尚未保存。')
