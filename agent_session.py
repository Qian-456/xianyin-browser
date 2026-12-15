import os,sqlite3,json,re
from typing import TypedDict
from pathlib import Path
from PySide6.QtCore import QStandardPaths
os.environ['LANGSMITH_TRACING']='false'
os.environ['LANGCHAIN_TRACING_V2']='false'
from langgraph.graph import StateGraph,START,END
from langgraph.checkpoint.sqlite import SqliteSaver

class State(TypedDict,total=False):
    event:dict
    turns:list
    status:str
    goal:str

def update(s):
    e=s['event'];turns=s.get('turns',[])
    if e['role']=='tool':return {'status':e['text'],'event':{}}
    if not turns or turns[-1]!=e:turns=turns+[e]
    state={'turns':turns[-10:],'event':{}}
    if e['role']=='user' and not re.fullmatch('继续|接着说|然后呢|继续上次任务',e['text']):
        state.update(goal=e['text'],status='')
    return state

class Session:
    def __init__(self,path=None):
        if path is None:
            root=Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
            root.mkdir(parents=True,exist_ok=True);path=root/'conversation.sqlite'
        self.conn=sqlite3.connect(str(path),check_same_thread=False)
        self.store=SqliteSaver(self.conn)
        g=StateGraph(State);g.add_node('remember',update);g.add_edge(START,'remember');g.add_edge('remember',END)
        self.graph=g.compile(checkpointer=self.store)
        self.cfg={'configurable':{'thread_id':'assistant'}}
    def state(self):return self.graph.get_state(self.cfg).values
    def forget(self):self.store.delete_thread('assistant')
    def note(self,role,text):
        if role not in ('user','assistant','tool') or not isinstance(text,str):return
        text=text.strip()
        if not text or re.search(r'密钥|验证码|密码|password|bearer |sk-|token=|https?://\S+\?',text,re.I):return
        self.graph.invoke({'event':{'role':role,'text':text[:320]}},self.cfg)
        # Limit historical checkpoint growth, not just the context sent to the model.
        if self.conn.execute('select count(*) from checkpoints').fetchone()[0]>75:
            s=self.state();self.forget()
            s['event']={'role':'tool','text':s.get('status','')}
            self.graph.invoke(s,self.cfg)
    def context(self,notes,tasks):
        s=self.state()
        return json.dumps(dict(preferences=[t[:120] for t,_ in notes[-5:]],
          tasks=[t[:100] for t,done in tasks if not done][-4:],goal=s.get('goal',''),
          status=s.get('status',''),turns=[dict(role=i['role'],text=i['text'][:150]) for i in s.get('turns',[])[-5:]]),ensure_ascii=False)

