"""Inspect local research steps without replaying operations or publishing any data."""
import sys,json
from pathlib import Path
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QComboBox,QPlainTextEdit,QPushButton

root=Path(sys.argv[1]).resolve()
sys.path.append(str(root))
from split_v1 import subset
tasks=subset()

def records(t):
    for name in ('private-unlimited','private-unlimited-resume','private-unlimited-recover','private-filtered','private-filtered-resume','private-filtered-recover'):
        for suffix in ('.failed','.json','.partial'):
            p=root/name/(t['task_id']+suffix)
            if p.exists():yield dict(json.loads(p.read_text(encoding='utf8')),folder=name)

def format_row(t):
    rows=[t['confirmed_task']]
    for r in records(t):
        rows.append(r['folder']+(' 续跑' if r.get('resumed') else ' 首次运行'))
        rows.append(f"{r['seconds']} s   {r.get('error') or r.get('stop')}")
        rows.append('最终结果与来源\n'+json.dumps(r.get('result',{}),ensure_ascii=False,indent=2))
        if r.get('first_action'):rows.append('Realtime 首步\n'+json.dumps([r['first_action'],r['calls']],ensure_ascii=False,indent=2))
        obs=iter(r.get('observations',[]))
        if not r.get('resumed'):rows.append(json.dumps(next(obs,{}),ensure_ascii=False,indent=2))
        for i,e in enumerate(r.get('events',[])):
            rows.append('第 %d 轮 · %s\n%s'%(i+1,e['stage'],json.dumps(e,ensure_ascii=False,indent=2)))
            if e.get('selected',[''])[0] in ('read','search'):
                rows.append('页面回读\n'+json.dumps(next(obs,{}),ensure_ascii=False,indent=2))
    return '\n\n'.join(rows)

if __name__=='__main__':
    app=QApplication([])
    w=QWidget();w.setWindowTitle('弦音 · 无整题时限 · 离线回放')
    col=QVBoxLayout(w)
    menu=QComboBox()
    for i,t in enumerate(tasks):
        if any(records(t)):menu.addItem(f"{i+1} · {t['category']}",i)
    col.addWidget(menu)
    panel=QPlainTextEdit();panel.setReadOnly(True);col.addWidget(panel)
    def show(*args):
        if menu.count():panel.setPlainText(format_row(tasks[menu.currentData()]))
    menu.currentIndexChanged.connect(show);show()
    w.resize(980,770);w.show();sys.exit(app.exec())
