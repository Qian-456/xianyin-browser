"""Hand an HTTPS page to the user's normal browser only after a local action."""
import os,re
from pathlib import Path
from PySide6.QtCore import QProcess,QTimer,QUrl
from navigation import safe,CHECK

def executable(name):
    folder={'Chrome':'Google/Chrome/Application/chrome.exe',
            'Edge':'Microsoft/Edge/Application/msedge.exe'}[name]
    for k in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
        if os.environ.get(k):
            exe=Path(os.environ[k])/folder
            if exe.is_file():return str(exe)

def allowed(u):
    return safe(u) and not re.search(r'(?i)(?:[?&#]|^)(?:access_token|id_token|code|token|session|password|auth|signature)=',u.toString())

def handoff(w,name):
    u=w.web.url()
    if not allowed(u):return '仅支持普通 HTTPS 网页，请手动处理登录、付款或含授权参数的链接。'
    exe=executable(name)
    if not exe:return '未找到 '+name+'。'
    ok,_=QProcess.startDetached(exe,[u.toString(QUrl.FullyEncoded)])
    return ('已交给 '+name+' 打开，弦音仍操作原标签页。') if ok else '启动浏览器失败。'

def check(pages,v,ok):
    w=pages.w
    if v is not w.web or not allowed(v.url()):return
    gen=w.gen
    def show(state):
        if gen!=w.gen or v is not w.web:return
        if state=='blocked' or not ok or state=='empty':
            pages.external.show()
            title='网站要求验证或拒绝访问' if state=='blocked' else '网页未能加载正文'
            w.statusBar().showMessage(title+'。可手动用 Chrome 打开，或在 ⋯ 中选择 Edge。',9000)
    def inspect():
        if gen==w.gen and v is w.web:w.js(CHECK,show)
    QTimer.singleShot(3500 if ok else 100,inspect)

