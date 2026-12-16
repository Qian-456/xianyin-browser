"""Read the active view or confirm one exact ordinary button."""
import json
from time import monotonic
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QMessageBox
from navigation import LINKS, safe


BUTTON = r"""(name,apply)=>{
 const matches=[...document.querySelectorAll('button[type=button]')].filter(b=>
   !b.form && !b.matches(':disabled') && !b.closest('a,form,[inert],[aria-disabled=true],[aria-hidden=true]')
   && b.checkVisibility({checkVisibilityCSS:true,checkOpacity:true})
   && (b.innerText||b.getAttribute('aria-label')||'').trim()===name)
 if(matches.length!==1)return false
 const b=matches[0],r=b.getBoundingClientRect()
 if(!b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)))return false
 if(!apply){globalThis.xyPreviewButton=b;return true}
 if(globalThis.xyPreviewButton!==b)return false
 delete globalThis.xyPreviewButton
 b.click()
 return true
}"""


def action(w,view,leaf,args,valid,finish,expire):
    deadline = monotonic()+10
    def run(expr, callback):
        if not valid():
            expire('页面已变化')
            return
        def received(raw):
            if not valid():
                expire('页面已变化')
                return
            try:
                callback(json.loads(raw))
            except Exception as exc:
                expire('页面操作未核验 '+type(exc).__name__)
        view.page().runJavaScript('JSON.stringify('+expr+')',1,received)

    query = args.get('query','').casefold()
    if leaf == 'locate':
        def located(coords):
            if not coords:
                return expire('需要唯一、可见且无遮挡的控件')
            from PySide6.QtCore import QPoint
            center = QPoint(round(coords[0]*view.width()), round(coords[1]*view.height()))
            pt = view.mapToGlobal(center)
            finish(dict(x=pt.x(),y=pt.y()))
        run("""(name=>{
            const hits=[...document.querySelectorAll('button,a[href],input,select,textarea,[role=button]')]
            .filter(b=>b.checkVisibility({checkVisibilityCSS:true,checkOpacity:true}) &&
                (b.getAttribute('aria-label')||b.innerText||b.labels?.[0]?.innerText||b.placeholder||'').trim()===name)
            if(hits.length!==1)return null
            const b=hits[0],r=b.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2
            return b.contains(document.elementFromPoint(x,y))?[x/innerWidth,y/innerHeight]:null
        })("""+json.dumps(args['name'])+")",located)
    elif leaf == 'results':
        def links(rows):
            unique = {}
            for title,url in rows:
                if query in title.casefold() and safe(QUrl(url)):
                    unique.setdefault(url,dict(title=title,url=url))
            finish(list(unique.values())[:30])
        run(LINKS,links)
    elif leaf == 'extract':
        run(r"""document.body.innerText.split(/\n+/).map(s=>s.trim()).filter(s=>s &&
            s.toLowerCase().includes("""+json.dumps(query)+r""")).join('\n').slice(0,8000)""",finish)
    elif leaf in ('wait','verify'):
        def poll():
            run('document.body.innerText.includes('+json.dumps(args['text'])+')',seen)
        def seen(found):
            if found:
                finish('已核对页面包含指定文字')
            elif leaf=='wait' and monotonic()<deadline:
                QTimer.singleShot(150,poll)
            else:
                expire('未找到指定文字')
        poll()
    else:
        name = args['name']
        expr = '('+BUTTON+')('+json.dumps(name)+','
        def confirm(found):
            if not found:
                return expire('需要唯一、无遮挡且不属于表单的普通按钮')
            box = QMessageBox(w)
            from PySide6.QtCore import Qt
            box.setTextFormat(Qt.PlainText)
            box.setText(view.url().host()+'\n点击「'+name+'」可能立即触发操作，继续吗？')
            box.setStandardButtons(QMessageBox.Yes|QMessageBox.No)
            box.setDefaultButton(QMessageBox.No)
            if box.exec()!=QMessageBox.Yes:
                return expire('已取消')
            run(expr+'true)',lambda ok:finish('已点击，请核对页面变化') if ok else expire('按钮已变化'))
        run(expr+'false)',confirm)
