"""Opt-in B experiment. Keep the source text locally, expose short evidence windows."""
import re
from compact_loop import terms, query_key, page_key
from capabilities import normalize
from specialists import check_answer
from research_tools import HELP, LOOKUP

PLAN="""Return JSON. First turn only: plan 1-5 evidence needs in dependency order, numbered from 1.
Return needs (list of objects with name and after), kind (operation), value (argument). Choose a relevant ID from last.links for read.
after lists earlier IDs required for this fact. Resolve the most distinctive clue first. Dates of reports may differ from event dates.
Record exact short supporting text for any needs, never use a URL alone as proof. Collect inputs, leave arithmetic to final synthesis.
Use one operation for the next gap. If blocked use another clue or defer with "defer":true. Finish once evidence suffices."""
STEP="""Reply only with one JSON object containing kind (operation) and value (argument). Never echo state, plan or history.
Read only from choices. Search a different query if none relevant. Use find for facts on already read pages.
Optional quotes is a list of objects with id (need number), source (observed page ID) and quote (literal excerpt under 140 chars).
Record only evidence containing the requested value. A candidate identity must fit the clues. Switch candidate on contradiction.
Use {"defer":true} if blocked, {"finish":true} if ready. No reasoning or other fields."""
FINAL="""Answer from read evidence only. Return JSON in order {"support":["S2"],"work":"one short equation or check","missing":[],"answer":""}.
For a single requested value use only the value in answer, no units or commentary unless requested. Put reasoning, lists, units and checks in work.
Compute in requested units before rounding. For rankings compare actual rows and list common entries in work.
For open requests provide a complete answer with observed links. If unsupported, leave answer empty and list gaps."""

def setup(items):
    nodes={}
    for item in items or []:
        if not isinstance(item,dict) or not str(item.get('name') or '').strip():continue
        name=str(item['name'])[:140]
        if any(x['name']==name for x in nodes.values()):continue
        deps=[]
        if isinstance(item.get('after'),list):
            for ref in item['after']:
                key=next((k for k,v in nodes.items() if str(k)==str(ref) or v['name']==ref),None)
                if key and key not in deps:deps.append(key)
        nodes[len(nodes)+1]=dict(name=name,after=deps)
    return nodes

def requirements(delta):
    for key in ('needs','plan','tasks'):
        value=delta.get(key)
        if isinstance(value,list) and value:return value
    return []

def actions(delta,initial):
    """Extract only candidates. normalize() and the research allowlist still apply."""
    choices=[delta]
    if isinstance(delta.get('ops'),list):choices.extend(delta['ops'])
    if initial:choices.extend(requirements(delta)[:1])
    for obj in choices:
        if not isinstance(obj,dict):continue
        op=obj.get('operation')
        if isinstance(op,dict):obj=op
        if isinstance(op,str) and not obj.get('kind'):obj=dict(obj,kind=op)
        if any(obj.get(k) for k in ('kind','tool','action')):return [obj]
        keys=[k for k in ('read','search','find','links') if k in obj]
        if len(keys)==1 and isinstance(obj[keys[0]],(str,int)):
            return [dict(kind=keys[0],value=obj[keys[0]])]
    return []

def ready(nodes,skip):
    return [i for i,x in nodes.items() if i not in skip and not x.get('quote')
            and all(nodes[j].get('quote') for j in x['after'])]

def record(nodes,items,pages):
    for item in items or []:
        if not isinstance(item,dict):continue
        i,s,q=item.get('id'),item.get('source'),item.get('quote')
        if type(i)!=int or i not in nodes or not isinstance(s,str) or s not in pages:continue
        if not isinstance(q,str) or not 3<=len(q.strip())<=400:continue
        if q.strip() in pages[s][1] and not nodes[i].get('quote'):
            nodes[i].update(source=s,quote=q.strip())

MEASURES=[
    (r'\b(?:hours?|seconds?|minutes?|duration|pace|time|speed)\b',r'\b\d{1,3}:\d\d:\d\d\b'),
    (r'\b(?:hours?|seconds?|minutes?|duration|pace|time|speed)\b',r'\b\d+\s*(?:hr|min|sec)\b'),
    (r'\b(?:distance|length|height|area|miles?|kilometers?|km)\b',r'\d\s*(?:km|miles?|kilometers?|feet|metres?|acres?)\b'),
    (r'\b(?:percent|percentage|rate)\b|%',r'\d\s*%'),
    (r'\b(?:score|scored|points?|margin)\b',r'\b\d{1,3}\s*[-–]\s*\d{1,3}\b'),
    (r'\b(?:price|cost|revenue|gross|sales)\b',r'[$€¥£]\s*\d'),
]

def excerpts(pages,topic,limit=5700,numeric=False):
    words=terms(topic)
    patterns=[re.compile(pattern,re.I) for trigger,pattern in MEASURES if numeric and re.search(trigger,topic,re.I)]
    meaningful=words-set('the when how from what who which for and use first have was its are with this that were'.split())
    parts=[]
    for s,(url,body) in pages.items():
        for k in range(0,len(body),350):
            chunk=body[k:k+380]
            score=len(words & terms(chunk)) + (k==0)
            if patterns and meaningful & terms(chunk):
                score+=sum(6 for pattern in patterns if pattern.search(chunk))
            parts.append((score,s,k,chunk))
    out={};seen=set()
    ordered=sorted(parts,key=lambda x:-x[0])
    # Give each requested kind of measure one relevant passage before filling by score.
    front=[]
    for pattern in patterns:
        best=next((row for row in ordered if pattern.search(row[3]) and meaningful & terms(row[3])),None)
        if best and best not in front:front.append(best)
    for score,s,k,chunk in front+ordered:
        if limit<=0:break
        if not score and s in out:continue
        if numeric and chunk in seen:continue
        chunks=out.setdefault(s,[])
        if len(chunks)>=5:continue
        if numeric:seen.add(chunk)
        chunks.append((k,chunk[:limit]))
        limit-=len(chunk)
    def join(chunks):
        pieces=[];end=-1
        for offset,text in sorted(chunks):
            if numeric and offset<=end:pieces[-1]+=text[end-offset:]
            else:pieces.append(text)
            end=max(end,offset+len(text))
        return ' … '.join(pieces)
    return {s:[pages[s][0],join(xs)] for s,xs in out.items()}

def repeated(tools,kind,value):
    if kind=='read':
        return int(value) not in tools.links or ('read',page_key(tools.links[int(value)][0])) in tools.seen
    if kind=='search' and tools.search_run>=2:return True
    return (kind,query_key(value)) in tools.seen

def final_read(tools,spec):
    """One useful unread result from the final successful search, or abstain."""
    from source_choices import scope,words
    from compact_loop import host,overlaps
    observations=tools.log['observations']
    if tools.stop or not observations:return
    last=observations[-1]
    if last.get('action')!='search' or last['result'].get('status')!='loaded':return
    query=last['value']
    domain=scope(query)
    required=spec and not any(spec.matches(url) for url,_ in tools.pages.values())
    fresh={page_key(u) for u,_ in last.get('links',[])}
    options=[]
    for i,_,_ in last['result'].get('links',[]):
        if i not in tools.links:continue
        url,title=tools.links[i]
        if page_key(url) not in fresh or repeated(tools,'read',str(i)) or overlaps(url,tools.blocked):continue
        if domain and not (host(url)==domain or host(url).endswith('.'+domain)):continue
        if required and not spec.matches(url):continue
        if re.search(r'/(?:search|tags?|login|crossword-solver|jobs|popular)(?:/|\?|$)',url,re.I):continue
        shared=words(title)&words(query)
        anchor=shared&words(tools.goal)
        if len(shared)<2 or not anchor:continue
        options.append((len(anchor),len(shared),-i))
    if options:return -max(options)[-1]

def research(tools,trace,first,root,ranked=False,directed=False,follow=False,numeric=False,early=False,explore=False):
    import lead_schedule as schedule
    leads={}
    from requested_source import requested,choose,evidence,verify
    from source_choices import pool
    from focus import CATALOG, MAP, focus
    if re.search(CATALOG+'|'+MAP,tools.goal,re.I):
        from compare_bc import Tree, PLAN as original, synthesize
        trace.data['route']='existing_specialist'
        return focus(tools,trace,Tree(),root,original.replace('Execute independent operations in one batch.',''),HELP+' '+LOOKUP,synthesize)
    nodes={};skip=set();tries={};last=first;stale=0
    spec=requested(tools.goal) if directed else None
    if spec:trace.data['requested_source']=vars(spec)
    selected=False
    trace.data['route']='ranked' if ranked else 'evidence'
    while not tools.stop:
        if spec and not selected:
            candidate=choose(spec,tools)
            if candidate:
                selected=True
                trace.data['preferred_link']=candidate
                last=tools.execute('read',str(candidate))
                if tools.stop:break
        if early and spec and tools.pages:
            from quantity_checks import early_interval
            answer=early_interval(tools.goal,spec,tools.pages)
            if answer:
                trace.data['matched_sources']=answer['support']
                trace.data['early_finish']=answer['method']
                return check_answer(verify(answer,answer['support'],tools.pages),tools)
        available=schedule.queue(nodes,skip,leads,tries) if explore else ready(nodes,skip)
        if nodes and not available:break
        current=available[0] if available else None
        state=dict(task=tools.goal,needs=nodes,active=current,last=last,history=tools.recent[-4:])
        if spec and not spec.named and not any(spec.matches(u) for u,_ in tools.pages.values()):
            state['required_host']=spec.site
        if ranked:
            choices=pool(tools,nodes[current]['name'] if current else tools.goal)
            trace.data.setdefault('choice_ids',[]).append([v[0] for v in choices])
            state['last']={k:v for k,v in last.items() if k not in ('links','alternatives')}
            if current:state['choices']=choices
            else:state['last']['links']=choices
            if not choices and tools.search_run<2:state['last']['next']='No relevant unread links. Search a distinct shorter clue.'
        elif current:
            state['choices']=last.get('links') or tools.menu(tools.links,nodes[current]['name'])[:4]
            state['last']={k:v for k,v in last.items() if k not in ('links','alternatives')}
        if current and tools.pages:
            state['memory']=excerpts(tools.pages,nodes[current]['name'],480)
        if explore and current:
            state['active_gap']=nodes[current]['name'].replace('_',' ')
            context={k:leads[k] for k in nodes[current]['after'] if k in leads and not nodes[k].get('quote')}
            if context:state['memory']={'unverified_leads':dict(list(context.items())[:2])}
            state['instruction']='Target active_gap. Use tentative leads to investigate the next relation, not as proof. Start a new targeted query if choices are unrelated.'
        delta=trace.ask((STEP if nodes else PLAN)+' '+HELP+' '+LOOKUP,state)
        if not nodes:
            nodes=setup(requirements(delta)) or {1:dict(name=tools.goal[:140],after=[])}
            trace.data['tree']=nodes
        record(nodes,delta.get('quotes'),tools.pages)
        if delta.get('finish'):break
        if current and delta.get('defer'):skip.add(current)
        queue=schedule.queue(nodes,skip,leads,tries) if explore else ready(nodes,skip)
        if not queue:break
        active=queue[0]
        trace.data.setdefault('focus',[]).append(active)
        if current and delta.get('defer'):continue
        ops=actions(delta,current is None)
        if not isinstance(ops,list) or not ops or not isinstance(ops[0],dict):
            trace.data.setdefault('parse_errors',[]).append(dict(keys=list(delta),active=current))
            if current==active:skip.add(active)
            continue
        try:
            kind,value=normalize(ops[0],tools.goal)
            if kind not in ('read','search','find','links'):raise ValueError()
        except ValueError as error:
            trace.data.setdefault('parse_errors',[]).append(dict(keys=list(delta),active=current,reason=str(error)))
            skip.add(active);continue
        if repeated(tools,kind,value) or (ranked and kind=='read' and int(value) not in {v[0] for v in choices}):
            if not ranked:choices=tools.menu(tools.links,nodes[active]['name'])
            trace.data.setdefault('replans',[]).append([active,kind,value])
            if not choices or stale:
                skip.add(active);stale=0
                last={'switch':'try a different independent clue'}
                continue
            last={'switch':'already tried or unavailable, read a relevant unused link','links':choices}
            stale+=1
            continue
        stale=0
        result=tools.execute(kind,value)
        last=dict(result)
        if kind=='read' and result.get('id') in tools.pages:
            s=result['id']
            last['excerpt']=excerpts({s:tools.pages[s]},nodes[active]['name']+' '+tools.goal,940)[s][1]
            last['links']=last.get('links',[])[:3]
        if explore:
            schedule.charge(nodes,tries,active)
            if kind=='read':schedule.update(leads,nodes,active,result.get('id'),tools.pages,tools.goal)
            trace.data.update(leads=leads,attempts=tries)
        else:
            tries[active]=tries.get(active,0)+1
            if tries[active]>=5:skip.add(active)
    trace.data['deferred']=sorted(skip)
    if follow:
        link=final_read(tools,spec)
        if link:
            extra=tools.execute('read',str(link))
            trace.data['final_read']=dict(link=link,id=extra.get('id'),status=extra.get('status'))
    if not tools.pages:return dict(answer='',status='no_evidence',missing=list(nodes))
    sources=excerpts(tools.pages,tools.goal+' '+' '.join(x['name'] for x in nodes.values()),numeric=numeric)
    packet=dict(task=tools.goal,needs=nodes,sources=sources)
    prompt=FINAL
    if spec:
        required=evidence(spec,tools.pages,tools.goal)
        trace.data['matched_sources']=list(required)
        if not required:return dict(answer='',status='insufficient',missing=['requested source not read'])
        for sid,(url,snippets) in required.items():
            excerpt=sources.get(sid,[url,''])[1]
            sources[sid]=[url,snippets+' … '+excerpt if snippets and snippets not in excerpt else excerpt]
        packet['required_source_ids']=list(required)
        prompt+=' Include a required source ID in support. Add source_quote with an exact short contiguous quote containing the numeric input from that source. Do not use prior knowledge for missing facts.'
    result=trace.ask(prompt,packet)
    refs=result.get('support')
    known=set(sources)|{x['source'] for x in nodes.values() if 'source' in x}
    if not isinstance(refs,list) or not refs or not all(isinstance(s,str) and s in known for s in refs):
        result['unsupported_answer']=result.get('answer')
        result['answer']=''
    result['answer']=str(result.get('answer') if result.get('answer') is not None else '').strip()
    result['status']='partial' if result.get('missing') else 'candidate'
    from quantity_checks import checked
    result=checked(tools.goal,result,sources)
    if spec:result=verify(result,required,sources)
    return check_answer(result,tools)
