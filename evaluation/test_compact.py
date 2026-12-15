"""Offline deterministic lifecycle and trace shape tests. No billable requests."""
import sys,json,re
from pathlib import Path
from compact_loop import Compact,FINAL,page_key
u='https://fixture.example.org/facts'
def checks():
    from channel import checked_event,service_blocked,ProviderError
    try:checked_event({'code':'Arrearage','message':'test'})
    except ProviderError as exc:assert str(exc)=='Arrearage' and service_blocked.is_set()
    else:raise AssertionError('billing rejection not caught')
    service_blocked.clear()
    c=Compact('price')
    todo=['task '+str(i) for i in range(12)]
    for i in range(10):
        c.note('read',u+str(i),'loaded','',[])
    assert len(c.actions)==10 and len(c.snapshot()['recent'])==8
    c=Compact('price')
    c.remember_query('Price   TODAY')
    c.note('search',u,'loaded','',[(u+'?utm_source=test','price'),(u,'price'),(u+'?page=2','other')])
    state=c.snapshot()
    assert len(state['candidates'])==2
    assert c.choose({'todo':todo,'action':'search','query':'price today'})[0]=='read'
    assert c.snapshot()['remaining']==todo
    c.note('read',u,'loaded','',[])
    assert len(c.snapshot()['candidates'])==1
    assert page_key(u+'#a')!=page_key(u+'#b')
    clock=[0]
    c=Compact('Compare public prices',lambda:clock[0],seconds=110)
    seen=[]
    def execute(kind,arg):
        seen.append(kind)
        if kind=='search':
            return 'https://www.bing.com/search','loaded','short snippet',[(u,'price')]
        clock[0]+=80
        return u,'loaded','Source data for the example offer. Price 25 dollars.',[]
    def fake(prompt,state,timeout):
        if prompt==FINAL:return {'answer':'25','support':[0]},{}
        return {'todo':['verify prices'],'action':'search','query':'Price'},{}
    assert c.run(execute,fake)['status']=='candidate'
    assert seen==['search','read'] and c.stop=='reserve' and c.events[-1]['stage']=='answer'
    assert c.events[1]['input']['remaining']==['verify prices']
    c=Compact('Compare public prices',lambda:clock[0])
    def slow(prompt,state,timeout):
        clock[0]+=200
        if state.get('evidence') and prompt!=FINAL:return {'action':'finish'},{}
        return fake(prompt,state,timeout)
    assert c.run(execute,slow)['status']=='candidate' and c.stop=='finish'
    c=Compact('test')
    assert c.run(lambda *_:(u,'challenge','private',[]),fake,first=u)=={'status':'user_required'}
    assert not c.events
    c=Compact('test')
    c.note('search',u,'loaded','',[(u,'abc')])
    c.note('search',u,'loaded','',[(u,'abc')]);c.snapshot()
    assert c.choose({'action':'search','query':'new'})==('read',u)
    c.note('read',u,'loaded','price and additional details on public page',[(u+'/next','next')])
    c.snapshot()
    c.queries.add('new')
    assert c.choose({'action':'search','query':'new'})==('finish',None)
    assert c.stop=='stalled'
    c=Compact('public research')
    c.flexible=True
    c.note('read',u,'denied','',[])
    other='https://other.example.net'
    c.note('search',other,'loaded','',[(u,'blocked'),(other,'new')])
    assert not c.stop and c.snapshot()['candidates']==[[0,'other.example.net','new']]
    c.note('read',other,'loaded','routine evidence text '*5,[])
    c.note('read',u,'login','',[])
    assert c.stop=='user_required'
    assert c.run(execute,fake)['status']=='candidate' and len(c.events)==1
    c=Compact('retry')
    def flaky(prompt,state,timeout):
        if not c.events:raise TimeoutError()
        return {'action':'finish'},{}
    assert c.run(execute,flaky)['status']=='no_evidence'
    assert [e['stage'] for e in c.events]==['network','plan']
    c=Compact('offer price')
    c.todo=['find price']
    for i in range(4):
        c.note('read',u+str(i),'loaded','irrelevant navigation text for other pages '+str(i),[])
    assert c.choose({'action':'search','query':'another','todo':c.todo})==('finish',None)
    assert c.stop=='stalled'
    c=Compact('test')
    c.note('read',u,'loaded','routine evidence text '*50,[])
    assert c.run(execute,lambda *_:({'action':'finish','answer':'bad','support':[2]},{}))['status']=='insufficient'
    print('PASS: revised plan, repeated query, two-search guard, time reserve, separate synthesis, blocked and invalid evidence')
def measure(base):
    before=after=count=0
    for p in base.glob('private-ab-*/*.json'):
        x=json.loads(p.read_text())
        if x['stop']!='budget':continue
        steps=[e for e in x['pages'] if e['status']=='loaded']
        if not steps:continue
        c=Compact('')
        history=0
        for e in steps:
            text=e['text'];history+=len(text)
            links=[(a,b) for b,a in re.findall(r'^\d+ (.+?) (https://\S+)$',text,re.M)]
            c.note('search' if 'bing.com/search' in e['url'] else 'read',e['url'],'loaded',text,links)
            before+=history
            after+=len(json.dumps(c.snapshot(),ensure_ascii=False))
        after+=len(json.dumps(c.snapshot(True),ensure_ascii=False))
        count+=1
    print('loaded-page context characters only, tasks, full-history, compact+final, reduction',count,before,after,round(1-after/before,4))
if __name__=='__main__':
    checks()
    if len(sys.argv)>1:measure(Path(sys.argv[1]))
