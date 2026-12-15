"""Single active requirement for the B research loop."""
import re,time
from specialists import paper_index,papers,check_answer,route_limit
from research_tools import encode
from compact_loop import page_key,terms
from capabilities import normalize,describe,anchored,merge_academic_sources

CATALOG=r'\b(ICLR|NeurIPS|ICML|CVPR|ACL|EMNLP)\s*([12]\d{3})\b'
MAP=r'\b(driving|nearby|directions|restaurants?|maps?)\b'
FOCUS="""Operate on ONE missing requirement per turn. Initially add separate, short requirements for all deliverables, then never add paraphrases. Do not let blocked fields erase others. Only mark the active requirement done. Use exactly one operation at a time. An active field may be deferred with "defer":true if blocked. Don't retry stale IDs. Finish only when all fields are supported or exhausted. Treat source IDs as evidence pointers."""
GEO="""Use nearby with value 'category near precise street address, city, state' or 'location type in city, state' to query map listings. Use drive with value 'origin address|numeric map listing ID' to verify driving distance for one named place. A city search alone proves no distance. Prefer map tools to web search for local places."""
BIB="""The catalogue is an independent published index of accepted main conference papers. Match the paper title, forum and author exactly. Verify academic status on the institution page, not from stale catalogue affiliations. Use the supplied recommendations keyed by anonymous reviewer. Preserve exact forum URLs and scores."""

def academic(tools,root):
    match=re.search(CATALOG,tools.goal,re.I)
    if not match:return []
    started=time.monotonic()
    try:
        url,digest,records=paper_index(root,*match.groups())
        rows=papers(records,tools.goal)
    except (OSError,ValueError,KeyError,TypeError) as e:
        tools.log['catalog_error']=type(e).__name__
        return []
    if not rows:return []
    best=rows[0]
    sid='S'+str(1+len(tools.log['observations']))
    content=encode(best)
    tools.pages[sid]=(url,content)
    result=dict(id=sid,record=best,source=url,status='indexed')
    tools.log['observations'].append(dict(id=sid,action='catalog',value=match[0],url=url,
        sha256=digest,text=content,result=result,seconds=round(time.monotonic()-started,3)))
    tools.save()
    results=[result]
    for target in [best['site']]+best['institutional_links']:
        if tools.stop or not target or not target.startswith('https://'):continue
        if not target.startswith(('https://iclr.cc/','https://neurips.cc/','https://icml.cc/','https://cvpr.thecvf.com/','https://aclanthology.org/')) and not re.match(r'https://[\w.-]+\.edu/',target):continue
        key=page_key(target)
        if key not in tools.index:
            i=len(tools.links)+1
            tools.index[key]=i
            tools.links[i]=(target,'Primary source')
        results.append(tools.execute('read',tools.index[key]))
    return results

def focus(tools,trace,tree,root,plan,help_text,synthesize):
    catalog=academic(tools,root)
    joined=merge_academic_sources(tools,catalog[0]) if catalog else None
    if joined:
        for name,fact,sources in joined:
            tree.update({'add':[{'name':name}]},tools.pages)
            tree.update({'done':[dict(id=len(tree.nodes),fact=fact,sources=sources)]},tools.pages)
        trace.data['tree']=tree.nodes
        draft=check_answer(synthesize(tools,trace,tree),tools)
        if draft['status']=='candidate':return draft
        trace.data['initial_checks']=draft
        tree.update({'add':[{'name':m} for m in draft.get('missing') or draft.get('checks') or ['verify remaining requirements']]},tools.pages)
    geo=bool(re.search(MAP,tools.goal,re.I))
    extra=(BIB if catalog else '')+(' '+GEO if geo else '')
    deferred=set();attempts={}
    results=[o['result'] for o in tools.log['observations'][:1] if o['action']!='catalog']+catalog
    def pending():return [i for i in tree.pending() if i not in deferred]
    while not tools.stop:
        active=next(iter(pending()),None)
        if tree.nodes and not active:break
        state=dict(task=tools.goal,active=active,available=describe(tools.goal),tasks=tree.nodes,deferred=sorted(deferred),
                   recent=tools.recent[-5:],results=results)
        if catalog:state['catalog']=catalog[0]['record']
        delta=trace.ask(plan+' '+help_text+' '+FOCUS+' '+extra,state)
        if tree.nodes:
            delta['add']=[n for n in (delta.get('add') or []) if isinstance(n,dict) and n.get('parent')==active and active and not tree.nodes[active]['parent']]
            delta['done']=[item for item in (delta.get('done') or []) if isinstance(item,dict) and item.get('id')==active and anchored(item,tools.pages)]
        else:delta['done']=[]
        tree.update(delta,tools.pages)
        trace.data['tree']=tree.nodes
        trace.data.setdefault('focus',[]).append(active)
        if active and active not in pending():continue
        active=next(iter(pending()),None)
        if not active:break
        if delta.get('defer'):
            deferred.add(active);continue
        ops=delta.get('ops') or []
        if not ops or not isinstance(ops[0],dict):
            if state['active']:deferred.add(active)
            continue
        op=ops[0]
        try:
            kind,value=normalize(op,tools.goal)
            result=tools.execute(kind,value)
        except ValueError as err:
            result={'status':'invalid','hint':str(err)}
        results=[result]
        # One deterministic follow-up for a confirmed location under a driving-distance constraint.
        if result.get('status')=='loaded' and '/maps/place/' in result.get('url','') and route_limit(tools.goal) is not None:
            target=tools.links.get(int(value)) if kind=='read' and value.isdigit() else None
            if target:
                parent=next((o for o in reversed(tools.log['observations']) if o['action']=='nearby' and
                             any(u==target[0] for u,_ in o.get('links',[]))),None)
                if parent:
                    origin=re.split(r'\s+near\s+',parent['value'],flags=re.I)[-1]
                    norm=lambda s:re.sub(r'[^a-z0-9]','',s.casefold())
                    if re.search(r'\d',origin) and any(norm(origin) in norm(t) for u,t in tools.pages.values() if '/maps/' not in u):
                        distance=tools.execute('drive',origin+'|'+value)
                        if distance.get('driving_miles'):
                            distance['within_limit']=min(distance['driving_miles'])<=route_limit(tools.goal)
                        results.append(distance)
        if result.get('status') in ('duplicate','empty','read_a_source_first','restricted','challenge','denied','unknown_id'):
            result['remaining_links']=tools.menu(tools.links,tree.nodes[active]['name'])
        meaningful=any(r.get('driving_miles') or r.get('matches') for r in results)
        attempts[active]=0 if meaningful else attempts.get(active,0)+1
        if attempts[active]>=5:
            deferred.add(active)
            tools.recent.append(['deferred',active,'unresolved','try another requirement'])
    trace.data['deferred']=sorted(deferred)
    if deferred and not tools.stop:tools.stop='unresolved_fields'
    return check_answer(synthesize(tools,trace,tree),tools)
