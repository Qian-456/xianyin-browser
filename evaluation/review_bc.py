"""Offline viewer and usage totals. No provider calls."""
import sys,json
from pathlib import Path

def metrics(d):
    rt=[sum(c.get('usage',{}).get(k,0) for c in d['calls']) for k in ('input_tokens','output_tokens')]
    plus=[sum(c.get('usage',{}).get(k,0) for c in d['events']) for k in ('prompt_tokens','completion_tokens')]
    cache=sum((c.get('usage',{}).get('prompt_tokens_details') or {}).get('cached_tokens',0) for c in d['events'])
    return rt+plus+[cache]

def rows(root):
    for folder in ['private-filtered']+[p.name for p in sorted(root.glob('private-xy-*-*'))]:
        for file in sorted((root/folder).glob('*.json')):
            d=json.loads(file.read_text('utf8'))
            yield folder,d

def main():
    root=Path(sys.argv[1]).resolve()
    data=list(rows(root))
    if '--stats' in sys.argv:
        for folder,d in data:
            print(folder,d['pos'],d['seconds'],metrics(d),len(d['events']),d.get('stop') or d.get('error') or 'incomplete')
        return
    sys.path.append(str(root))
    from split_v1 import subset
    from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QComboBox,QPlainTextEdit
    tasks=subset()
    app=QApplication([])
    w=QWidget();w.setWindowTitle('弦音 | A · B · C 离线回放')
    col=QVBoxLayout(w);runs=QComboBox();steps=QComboBox()
    text=QPlainTextEdit();text.setReadOnly(True)
    for control in [runs,steps,text]:col.addWidget(control)
    for f,d in data:
        label=f.replace('private-filtered','A · Edge').replace('private-xy-','弦音 · ')
        runs.addItem(f"{label}   #{d['pos']}   {d['seconds']} s   {d.get('stop') or d.get('error') or '未完成'}")
    def change(i):
        if i<0:return
        f,d=data[i];t=tasks[d['pos']-1]
        assert d['id']==t['task_id']
        steps.clear()
        def add(title,obj):
            steps.addItem(title,json.dumps(obj,ensure_ascii=False,indent=2))
        add('任务与结果',dict(task=t['confirmed_task'],usage_RT_in_out_Plus_in_out_cached=metrics(d),
            result=d.get('result'),tree=d.get('tree'),focus=d.get('focus'),deferred=d.get('deferred'),fallback=d.get('fallback')))
        add('Realtime 首次搜索',[d.get('first_action'),d['calls']])
        for j,o in enumerate(d['observations'],1):add(f"S{j} · {o['action']} · {o['seconds']} s",o)
        for j,e in enumerate(d['events'],1):add(f"Plus {j} · {e.get('stage','chat')} · {e.get('seconds')} s",e)
    steps.currentIndexChanged.connect(lambda _:text.setPlainText(steps.currentData() or ''))
    runs.currentIndexChanged.connect(change)
    change(runs.currentIndex());w.resize(1050,830);w.show();sys.exit(app.exec())
if __name__=='__main__':main()
