"""Local read-only replay viewer. Never dispatches actions or calls a model."""
from pathlib import Path
import json,sys,datetime
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QPlainTextEdit,QLabel,QPushButton,QSplitter
from PySide6.QtCore import Qt
base=Path(sys.argv[1]).resolve()
sys.path.append(str(base))
from split_v1 import subset
tasks=subset()
def pretty(x):return json.dumps(x,ensure_ascii=False,indent=2)
def row(arm,t):
    root=base/('private-ab-'+arm)
    uid=t['task_id']
    dest=root/(uid+'.json')
    event=root/'events'/(uid+'.jsonl')
    d=json.loads(dest.read_text('utf8')) if dest.exists() else {}
    items=[];seen=set();damaged=0
    if event.exists():
        for line in event.read_text('utf8',errors='replace').split('\n'):
            if not line:continue
            try:v=json.loads(line)
            except ValueError:
                damaged+=1
                continue
            stamp=datetime.datetime.fromtimestamp(v['ts']).strftime('%H:%M:%S.%f')[:-3]
            name=v['event']
            seen.add(name)
            body=v['data']
            if name=='conversation.item.create':
                obj=body['item'];body=obj.get('output') or obj.get('content',[{}])[0].get('text') or obj
            items.append(stamp+'   '+name+'\n'+(body if isinstance(body,str) else pretty(body)).replace('<TASK_FROM_LOCAL_SPLIT>',t['confirmed_task']))
    if damaged:items.insert(0,f'有 {damaged} 行记录不完整。请对照页面与解析动作核查。')
    if arm=='plus' and items and 'plan.in' not in seen:
        from compare_todo import PLAN
        items.insert(0,'根据固定模板重建规划输入\n'+PLAN+'\n'+t['confirmed_task'])
    summary={k:d[k] for k in ('version','model','stop','error','match','used_at','seconds','setup','started','ended','planner') if k in d}
    text=[pretty(summary) if d else ('运行中或中断' if items else '尚未开始')]
    if d:
        text+=['最终输出\n'+d.get('reply','（无）'),'页面加载\n'+pretty(d.get('loads',[]))]
        if not items:
            text+=['首批只保存了观察和解析结果。下面按轮次重建，缺少原始请求和清单正文。']
        for i,page in enumerate(d['pages']):
            name=f'第 {i+1} 步 · {page["status"]}'
            text+=[name+'\n'+page['url']+'\n'+page['text']]
            if i<len(d['actions']):text+=['解析动作\n'+pretty(d['actions'][i])]
        text+=['逐次用量和耗时\n'+pretty(d['calls'])]
    return '\n\n'.join(text),'\n\n'.join(items) or '无逐轮原始消息。请查看页面与动作。'

def main():
    app=QApplication([])
    win=QWidget();win.setWindowTitle('弦音 · 本地只读回放')
    col=QVBoxLayout(win);bar=QHBoxLayout();col.addLayout(bar)
    pick=QComboBox();view=QComboBox();view.addItems(['页面与动作','原始消息与规划'])
    for i,t in enumerate(tasks):pick.addItem(f"{i+1:02d}    {t['category']}    {t['task_id']}")
    refresh=QPushButton('刷新本题')
    for x in (pick,view,refresh):bar.addWidget(x)
    task=QPlainTextEdit();task.setReadOnly(True);task.setMaximumHeight(120);col.addWidget(task)
    split=QSplitter(Qt.Horizontal);col.addWidget(split,1)
    panels=[]
    for label in ('千问 Realtime','千问 Realtime + Plus'):
        container=QWidget();layout=QVBoxLayout(container);layout.addWidget(QLabel(label))
        body=QPlainTextEdit();body.setReadOnly(True);layout.addWidget(body);panels.append(body);split.addWidget(container)
    def show(*args):
        t=tasks[pick.currentIndex()]
        task.setPlainText(t['confirmed_task'])
        for arm,panel in zip(('solo','plus'),panels):
            panel.setPlainText(row(arm,t)[view.currentIndex()])
    pick.currentIndexChanged.connect(show);view.currentIndexChanged.connect(show);refresh.clicked.connect(show)
    show();win.resize(1280,850);win.show();return app.exec()
if __name__=='__main__':sys.exit(main())
