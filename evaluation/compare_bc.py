"""B vs native Deep Agents on Xianyin. Only run explicitly on the fixed training split."""
import os,sys,time,json,threading,traceback,re
from pathlib import Path
for key in ('LANGSMITH_TRACING','LANGCHAIN_TRACING_V2','LANGCHAIN_TRACING'):
    os.environ[key]='false'
import httpx
from research_tools import Research, encode, RULES, HELP, LOOKUP
from xy_research import Xianyin
from checked_turn import CheckedReplay
from replay_plan import public,norm
from compact_loop import page_key

BASE='https://dashscope.aliyuncs.com/compatible-mode/v1'
PLAN="""You plan public research. Return JSON only. Initially add each required field as a separate task. Add children as entities emerge. Use task IDs from state. Send changes only, never repeat the plan. Mark done only with read-page IDs supporting the fact. Execute independent operations in one batch. Finish when complete or when no useful path remains. Schema:
{"add":[{"name":"requirement","parent":0}],"done":[{"id":1,"sources":["S2"],"fact":"verified value"}],"ops":[{"kind":"read","value":"1"}],"finish":false}.
Use links to locate missing primary sources. Use find to locate details in earlier pages. Keep facts succinct."""
FINAL="""Write the answer from the supplied read pages only. Cross-check every requirement. Cite observed URLs. Return JSON {"answer":"full answer","missing":["unresolved field"]}. State limitations, don't invent details."""
class EndResearch(RuntimeError):pass

class Trace:
    halt=None
    def __init__(self,path,goal,data):
        self.path=path;self.goal=goal;self.data=data
        self.lock=threading.RLock()
        self.client=httpx.Client(timeout=45,trust_env=False,follow_redirects=False,
            event_hooks={'request':[self.begin],'response':[self.end]})
    def save(self):
        with self.lock:
            self.data['seconds']=round(time.time()-self.data['started'],3)
            tmp=self.path.with_suffix('.tmp')
            tmp.write_text(encode(self.data).replace(encode(self.goal)[1:-1],'<TASK_FROM_LOCAL_SPLIT>'),encoding='utf8')
            tmp.replace(self.path)
    def begin(self,req):
        if self.halt and self.halt():raise EndResearch('research stopped')
        if str(req.url)!=BASE+'/chat/completions':raise ValueError('Unexpected endpoint')
        req.extensions['start']=time.time()
    def end(self,res):
        raw=res.read()
        with self.lock:
            req=res.request
            payload=json.loads(req.content)
            now=time.time()
            body=json.loads(raw) if res.is_success else {}
            event=dict(input=payload,output=body.get('choices',[]),usage=body.get('usage',{}),
                       status=res.status_code,started=req.extensions['start'],seconds=round(now-req.extensions['start'],3))
            self.data['events'].append(event)
            self.save()
            print(self.data['arm'],self.data['pos'],'plus',len(self.data['events']),res.status_code,event['usage'].get('total_tokens'),flush=True)
    def ask(self,prompt,state):
        for attempt in range(2):
            try:
                res=self.client.post(BASE+'/chat/completions',
                    headers={'Authorization':'Bearer '+os.environ['DASHSCOPE_API_KEY']},
                    json=dict(model='qwen-plus',temperature=0,enable_thinking=False,max_tokens=4096,
                    response_format={'type':'json_object'},messages=[dict(role='system',content=RULES+' '+prompt),
                    dict(role='user',content=encode(state))]))
                res.raise_for_status()
                value=json.loads(res.json()['choices'][0]['message']['content'])
                if not isinstance(value,dict):raise ValueError('object expected')
                return value
            except (httpx.TransportError,ValueError):
                if attempt:raise

class Tree:
    def __init__(self):
        self.nodes={}
    def update(self,delta,pages):
        for obj in delta.get('add') or []:
            if not isinstance(obj,dict) or not obj.get('name'):continue
            parent=obj.get('parent') or 0
            if parent and parent not in self.nodes:continue
            if not any(n['name']==obj['name'] and n['parent']==parent for n in self.nodes.values()):
                self.nodes[len(self.nodes)+1]=dict(name=obj['name'],parent=parent)
        for obj in delta.get('done') or []:
            if not isinstance(obj,dict):continue
            sources=obj.get('sources')
            if obj.get('id') in self.nodes and obj.get('fact') and isinstance(sources,list) and sources and all(s in pages for s in sources):
                self.nodes[obj['id']].update(fact=obj['fact'],sources=sources)
    def pending(self):
        return [i for i,n in self.nodes.items() if not n.get('fact')]

def lightweight(tools,trace,first,root):
    from focus import focus
    mode=os.getenv('XY_RESEARCH_MODE')
    if mode in ('evidence','ranked','source','direct','follow','numeric','early','leads'):
        from evidence_loop import research
        trace.data['mode']=mode
        return research(tools,trace,first,root,ranked=mode=='ranked',
                        directed=mode in ('source','direct','follow','numeric','early','leads'),
                        follow=mode in ('follow','numeric','early','leads'),numeric=mode in ('numeric','early','leads'),
                        early=mode in ('early','leads'),explore=mode=='leads')
    return focus(tools,trace,Tree(),root,PLAN.replace('Execute independent operations in one batch.',''),HELP+' '+LOOKUP,synthesize)

def batch_baseline(tools,trace,first):
    tree=Tree()
    results=[first];idle=0;last=0
    while not tools.stop:
        state=dict(task=tools.goal,tasks=tree.nodes,recent=tools.recent[-5:],results=results)
        delta=trace.ask(PLAN+' '+HELP+(' '+LOOKUP if tools.pages or tools.links else ''),state)
        tree.update(delta,tools.pages)
        trace.data['tree']=tree.nodes
        if delta.get('finish') or not delta.get('ops'):break
        results=[]
        for op in delta['ops']:
            if isinstance(op,dict):
                results.append(tools.execute(op.get('kind'),op.get('value')))
                if results[-1].get('status') in ('duplicate','read_a_source_first'):break
            if tools.stop:break
        count=len(tree.nodes)-len(tree.pending())
        idle=idle+1 if count<=last else 0
        last=count
        if idle>=5:
            tools.stop='no_new_verified_fields'
            break
    return synthesize(tools,trace,tree)

def synthesize(tools,trace,tree):
    if not tools.pages:return dict(answer='',missing=tree.pending(),status='no_evidence')
    sources={k:[u,t[:1500]] for k,(u,t) in tools.pages.items()}
    result=trace.ask(FINAL+' Copy URLs verbatim, do not construct URLs. Omit unverified fields. For review records provide every reviewer ID with corresponding recommendation, cite forum, title and verified profile. Do not infer positions from author order. Never infer distance from proximity.',dict(task=tools.goal,tasks=tree.nodes,sources=sources))
    result['pending']=tree.pending()
    result['unverified_urls']=unverified_urls(result.get('answer',''),tools)
    result['status']='partial' if tree.pending() or result.get('missing') or not tree.nodes or result['unverified_urls'] else 'candidate'
    return result

def unverified_urls(answer,tools):
    import re
    known={url for url,_ in tools.pages.values()}|{url for url,_ in tools.links.values()}
    return sorted({u.rstrip('.,);') for u in re.findall(r'https?://[^\s<>"]+',str(answer))}-known)

def native(tools,trace,first):
    from deepagents import create_deep_agent
    from langchain_openai import ChatOpenAI
    from deepagents.backends import StateBackend
    def research(kind:str,value:str)->str:
        """Use a public read-only browser operation. kind is search, read, links or find. value is a query, numeric link ID or keyword. Stop on stop status."""
        return encode(tools.execute(kind,value))
    model=ChatOpenAI(model='qwen-plus',api_key=os.environ['DASHSCOPE_API_KEY'],base_url=BASE,
        http_client=trace.client,temperature=0,max_retries=1,timeout=45,streaming=False,
        extra_body={'enable_thinking':False},use_responses_api=False)
    agent=create_deep_agent(model=model,tools=[research],backend=StateBackend(),
        system_prompt=RULES+' '+HELP+' '+LOOKUP+' Use research for the web. Track each required field. On stop, return your partial answer immediately. No external writes.')
    trace.halt=lambda:bool(tools.stop)
    try:
        result=agent.invoke({'messages':[{'role':'user','content':encode({'task':tools.goal,'first_search':first})}]})
    except Exception:
        if not tools.stop:raise
        trace.halt=None
        trace.data['fallback']='common_synthesis'
        return synthesize(tools,trace,Tree())
    trace.data['tree']=result.get('todos',[])
    answer=result['messages'][-1].content
    return dict(answer=answer,status='ungraded',unverified_urls=unverified_urls(answer,tools))

def run(root,arm,n,tag):
    sys.path.append(str(root))
    from split_v1 import subset
    tasks=subset()
    if not 1<=n<=len(tasks):raise ValueError('invalid training index')
    task=tasks[n-1];goal=task['confirmed_task']
    if arm=='B' and tag.isalnum() and task['category']=='InteractionTests':
        from fixture_lane import run_fixture
        return run_fixture(task,root,n,tag,Trace)
    if task['category'] not in ('OM2W2','GAIA','BrowseComp','WebBenchREAD') or arm not in ('B','C') or not tag.isalnum():raise ValueError('read-only research only')
    urls=list(dict.fromkeys(x.rstrip('.,);') for x in re.findall(r'https?://[^\s"<>]+',goal)))
    if any(not public.public_url(u) for u in urls):raise ValueError('source needs manual review')
    folder=root/('private-xy-'+tag+'-'+arm);folder.mkdir(exist_ok=True)
    dest=folder/(task['task_id']+'.json')
    if dest.exists():raise FileExistsError('preserve prior run')
    window=Xianyin()
    if arm=='C':import deepagents,langchain_openai
    data=dict(arm=arm,pos=n,id=task['task_id'],engine='app.Browser/ResearchPage',events=[],calls=[],observations=[],started=time.time())
    trace=Trace(dest,goal,data)
    provider = os.getenv('XY_BU_SEARCH', 'bing')
    search_window = window
    if provider != 'bing':
        if arm != 'B' or os.getenv('XY_RESEARCH_MODE') != 'leads':
            raise ValueError('alternate search requires B leads')
        from web_provider import SearchWindow
        search_window = SearchWindow(window, provider, data)
    tools=Research(goal,data,trace.save,search_window)
    direct=arm=='B' and os.getenv('XY_RESEARCH_MODE') in ('direct','follow','numeric','early','leads')
    from requested_source import first_title,concise
    title_query=first_title(goal) if direct else None
    def work():
        try:
            if urls:
                for idx,url in enumerate(urls,1):
                    tools.index[page_key(url)]=idx
                    tools.links[idx]=(url,'User source')
                data['first_action']={'read':1}
                first=tools.execute('read',1)
            elif title_query:
                data['first_action']={'search':title_query,'origin':'requested_title'}
                first=tools.execute('search',title_query)
            else:
                rt=CheckedReplay('qwen')
                try:
                    rt.setup('For the public read-only research request, call search once with concise relevant terms. Never attempt login or writes. Do not answer the task.')
                    pick=rt.turn(goal,data['calls'],False)
                    data['first_action']=pick
                finally:rt.close()
                query=pick.get('search')
                if direct and isinstance(query,str):query=concise(query)
                first=tools.execute('search',query) if query else {}
            data['result']=lightweight(tools,trace,first,root) if arm=='B' else native(tools,trace,first)
            if task.get('answer') and data['result'].get('answer'):
                data['exact_match']=norm(data['result']['answer'])==norm(task['answer'])
            data['stop']=tools.stop or 'finish'
        except Exception as exc:
            data['error']=type(exc).__name__
            print('error',type(exc).__name__,[(Path(f.filename).name,f.lineno) for f in traceback.extract_tb(exc.__traceback__)[-6:]],flush=True)
            raise SystemExit(1) from None
        finally:
            trace.save()
            print(arm,n,data.get('stop'),data['seconds'],flush=True)
            tools.close();trace.client.close()
    window.run(work)
if __name__=='__main__':
    run(Path(sys.argv[1]).resolve(),sys.argv[2],int(sys.argv[3]),sys.argv[4])
