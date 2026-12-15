"""Windows live probes on synthetic inputs. No external services or personal documents."""
import argparse
from dataclasses import asdict
from pathlib import Path
import json
import os
import subprocess
import time
from uuid import uuid4
from zipfile import ZipFile

from desktop import native,costs,office
from desktop import direct,interfaces
from desktop.feature_run import windows,exposed
from desktop.features import Request


def fixture(folder,suffix):
    token = 'xy'+uuid4().hex[:12]
    path = folder/(token+suffix)
    if suffix in ('.odt','.ods'):
        office.create_sample(path)
    elif suffix=='.html':
        path.write_text('<!doctype html><title>'+token+'</title><h1>'+token+'</h1>','utf8')
    elif suffix=='.zip':
        with ZipFile(path,'x') as z:
            z.writestr(token+'.txt',token)
    elif suffix=='.md':
        path.write_text('# '+token,'utf8')
    else:
        raise ValueError('no fixture')
    return path


def top_visible(h):
    import ctypes as c
    from ctypes import wintypes as w
    r = w.RECT()
    u = native.u
    if not u.IsWindowVisible(h) or u.IsIconic(h) or not u.GetWindowRect(h,c.byref(r)):
        return False
    # Require the title strip to be on screen at three points. Report center separately.
    width = r.right-r.left
    return width>180 and all(u.GetAncestor(u.WindowFromPoint(
        w.POINT(r.left+width*i//4,r.top+24)),2)==h for i in (1,2,3))


def await_window(app,prior,match,timeout=12):
    with costs.step('verify_window'):
        until = time.monotonic()+timeout
        while time.monotonic()<until:
            for target in windows(app):
                h,pid = target
                if target in prior or native.pid(h)!=pid or not match(native.title(h)):
                    continue
                if not exposed(h) and not top_visible(h):
                    from desktop.wps_writer import show
                    show(h)
                center = exposed(h)
                if (center or top_visible(h)) and native.pid(h)==pid and match(native.title(h)):
                    op = costs.current.get()
                    if op:
                        op.row['window_evidence'] = 'center' if center else 'title_strip'
                    return target
            time.sleep(.08)
    return None


def find_sample(app,token):
    # Search the accessibility tree for this run's nonce only. Never read document text.
    from pywinauto.uia_defines import IUIA
    from pywinauto.uia_element_info import UIAElementInfo
    from desktop.platform_actions import front_layer
    api = IUIA()
    cond = api.iuia.CreatePropertyCondition(30005,token)
    with costs.step('verify_sample_marker'):
        for h,pid in windows(app):
            with front_layer((h,pid)):
                if not exposed(h):
                    continue
                root = UIAElementInfo(h).element
                hit = root.FindFirst(4,cond)
                if hit and not hit.CurrentIsOffscreen and native.pid(h)==pid:
                    costs.current.get().row['window_evidence'] = 'visible_marker'
                    return h,pid
    return None


def file_case(app,ext,folder):
    with costs.step('fixture',tool=False):
        path = fixture(folder,ext)
    # A fresh marker can be observed in a tab on a reused HWND.
    prior = set(windows(app))
    direct.launch_file(app,path)
    target = await_window(app,set(),lambda title:path.stem in title,timeout=5)
    if not target:
        from desktop.platform_actions import front_layer
        for candidate in windows(app):
            if path.stem in native.title(candidate[0]):
                with front_layer(candidate):
                    target = await_window(app,set(),lambda title:path.stem in title,timeout=3)
                break
    if not target:
        target = find_sample(app,path.stem)
    if target and target not in prior and ext in ('.ods','.odt','.zip') and app in ('LibreOffice','360压缩'):
        h,pid = target
        title = native.title(h)
        if native.pid(h)==pid and path.stem in title and not title.startswith('*'):
            native.u.PostMessageW(h,16,0,0)
    return bool(target)


def profile_pid(pid,profile):
    from win32com.client import GetObject
    with interfaces.apartment():
        return any('-env:UserInstallation='+profile.as_uri() in (proc.CommandLine or '')
                   for proc in GetObject('winmgmts:').ExecQuery(
                       'SELECT CommandLine FROM Win32_Process WHERE ProcessId='+str(pid)))


def blank_case(app,kind,folder):
    prior = set(windows(app))
    profile = folder/'lo-window'
    marker = interfaces.OFFICE_FLAGS[kind]
    direct.new_office(app,kind,profile)
    target = None
    deadline = time.monotonic()+20
    try:
        with costs.step('verify_blank'):
            while time.monotonic()<deadline:
                for h,pid in windows(app):
                    if (h,pid) in prior or marker not in native.title(h).lower():
                        continue
                    if not target and profile_pid(pid,profile):
                        target = h,pid
                    if (h,pid)!=target:
                        continue
                    dialogs = [child for child in native.windows() if native.pid(child)==pid
                               and native.u.GetWindow(child,4)==h and native.cls(child)=='SALSUBFRAME']
                    if dialogs:
                        # Dismiss only the startup chooser in this run's isolated profile.
                        if not costs.current.get().row.get('fixture_dialog'):
                            costs.current.get().row['fixture_dialog'] = True
                            for child in dialogs:
                                native.u.PostMessageW(child,16,0,0)
                        continue
                    if native.pid(h)==pid and (exposed(h) or top_visible(h)):
                        costs.current.get().row['window_evidence'] = 'center' if exposed(h) else 'title_strip'
                        return True
                time.sleep(.12)
        return False
    finally:
        if target:
            h,pid = target
            if native.pid(h)==pid and marker in native.title(h).lower() and not native.title(h).startswith('*'):
                native.u.PostMessageW(h,16,0,0)


def com_case(kind,office_session):
    with costs.step('com_sample',tool=False):
        app,doc = office_session.create(kind)
        token = 'xy'+uuid4().hex[:12]
        try:
            with costs.step('write_and_read'):
                if kind=='文字':
                    doc.Range(0,0).InsertAfter(token)
                    return doc.Content.Text.rstrip('\r\n')==token
                if kind=='表格':
                    cell = doc.Worksheets.Item(1).Cells.Item(1,1)
                    cell.Value = token
                    return cell.Value==token
                slide = doc.Slides.Add(1,12)
                field = slide.Shapes.AddTextbox(1,40,40,300,60).TextFrame.TextRange
                field.Text = token
                return field.Text==token
        finally:
            with costs.step('close_own_sample'):
                if kind=='演示':
                    doc.Saved = True
                    doc.Close()
                else:
                    doc.Close(False)


def convert_case(ext,folder):
    with costs.step('fixture',tool=False):
        path = fixture(folder,'.ods' if ext=='xlsx' else '.odt')
    dest = path.with_suffix('.'+ext)
    if not direct.convert(path,dest):
        return False
    if ext=='pdf':
        return True
    with ZipFile(dest) as z:
        return any(b'Blue Harbor' in z.read(name) for name in z.namelist() if name.endswith('.xml'))


class Browser:
    def __init__(self):
        self.manager = self.browser = None

    def check(self,app,item,folder):
        exe = direct.require(app,item.name,item.backend).executable
        if self.browser is None:
            with costs.step('isolated_browser'):
                from playwright.sync_api import sync_playwright
                self.manager = sync_playwright().start()
                self.browser = self.manager.chromium.launch_persistent_context('',
                    executable_path=str(exe),headless=False,offline=True,
                    args=['--disable-background-networking','--no-first-run'])
                self.context = self.browser
                with costs.step('discover_pages'):
                    index = self.context.new_page()
                    try:
                        index.goto('chrome://chrome-urls/',timeout=10000)
                        index.locator('a').first.wait_for(state='attached',timeout=5000)
                        links = index.locator('a').evaluate_all('xs=>xs.map(x=>x.href)')
                        self.routes = {u.rstrip('/') for u in links if u.startswith('chrome://')}
                    finally:
                        index.close()
        if item.backend=='file':
            path = fixture(folder,'.html')
            url = path.as_uri()
        else:
            url = direct.page_url(app,item.name)
            costs.current.get().row['advertised'] = url.rstrip('/') in self.routes
        with costs.step('open_and_verify'):
            page = self.context.new_page()
            try:
                page.goto(url,wait_until='domcontentloaded',timeout=8000)
                if item.backend=='file':
                    return page.url==url and page.title()==path.stem
                target = url.rstrip('/')
                allowed = {target}
                if target=='chrome://newtab':
                    allowed.add('chrome://new-tab-page')
                page.wait_for_function('() => document.title.length>0 && document.body.childElementCount>0',
                                       timeout=5000)
                return page.url.rstrip('/') in allowed and bool(page.title())
            finally:
                page.close()

    def close(self):
        if self.browser:
            self.browser.close()
        if self.manager:
            self.manager.stop()


def run_item(m,item,folder,browser,session):
    key = item.name
    if item.backend=='metadata':
        return bool(interfaces.query(Request(m.app,'查询','版本'))[1])
    if item.backend=='com':
        return com_case(key[2:],session)
    if item.backend=='convert':
        return convert_case(key[2:],folder)
    if item.backend=='cli':
        return blank_case(m.app,key[2:],folder)
    if item.backend=='page' or (item.backend=='file' and m.get('设置') and m.get('设置').backend=='page'):
        return browser.check(m.app,item,folder)
    if item.backend=='file':
        return file_case(m.app,key[2:],folder)
    raise ValueError('unknown backend')


def run_app(app,folder,version,live):
    summary = dict(app=app,version=version,operations=[])
    def measure(name,backend,iteration,fn):
        op = costs.Operation(folder/'operations.jsonl',app,'接口',name,group='train',version=version)
        op.row.update(phase='first' if not iteration else 'repeat',backend=backend,iteration=iteration)
        value = None
        try:
            with op.bind():
                value = fn()
            result = 'verified' if value else 'unverified'
            if backend=='catalog' and value and not value.executable:
                result = value.issues[0]
        except Exception as exc:
            result = 'error'
            op.row['error_type'] = type(exc).__name__
        if not op.finish(result):
            raise RuntimeError('log unavailable')
        row = {key:op.row[key] for key in ('id','feature','backend','phase','elapsed_ms','result')}
        summary['operations'].append(row)
        print(app,name,iteration,result,round(row['elapsed_ms']),op.row.get('error_type',''),flush=True)
        return value
    m = None
    for i in (0,1):
        m = measure('能力发现','catalog',i,lambda:interfaces.discover(app))
    if m:
        summary.update(associations=list(m.extensions),protocols=list(m.protocols),issues=list(m.issues),
                       actions=[asdict(x) for x in m.actions])
        browser = Browser()
        session = direct.OfficeSession()
        try:
            for item in m.actions:
                if live or item.access=='read':
                    for i in (0,1):
                        measure(item.name,item.backend,i,lambda:run_item(m,item,folder,browser,session))
        finally:
            session.close()
            browser.close()
    (folder/(app+'.json')).write_text(json.dumps(summary,ensure_ascii=False,indent=2),'utf8')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--live',action='store_true',help='Also open synthetic samples and create blank documents')
    opt = p.parse_args()
    root = Path(__file__).parent
    split = json.loads((root/'basic_split.json').read_text('utf-8-sig'))
    version = subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    folder = Path(os.environ['LOCALAPPDATA'])/'XYBasicTrial'/'interfaces'/(
        time.strftime('%Y%m%d-%H%M%S')+'-'+version[:8]+'-'+uuid4().hex[:6])
    folder.mkdir(parents=True)
    print('trial',folder.name,flush=True)
    for app in split['train']:
        run_app(app,folder,version,opt.live)


if __name__=='__main__':
    main()
