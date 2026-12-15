"""Offline deterministic lifecycle and trace shape tests. No billable requests."""
import sys,json,re
from pathlib import Path
from compact_loop import Compact,FINAL
u='https://fixture.example.org/facts'
def checks():
    from channel import checked_event,service_blocked,ProviderError
    try:checked_event({'code':'Arrearage','message':'test'})
    except ProviderError as exc:assert str(exc)=='Arrearage' and service_blocked.is_set()
    else:raise AssertionError('billing rejection not caught')
    service_blocked.clear()
    clock=[0]
    c=Compact('Compare public prices',lambda:clock[0])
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
    c=Compact('test')
    assert c.run(lambda *_:(u,'challenge','private',[]),fake,first=u)=={'status':'user_required'}
    assert not c.events
    c=Compact('test')
    c.note('search',u,'loaded','',[(u,'abc')])
    c.note('search',u,'loaded','',[(u,'abc')]);c.snapshot()
    assert c.choose({'action':'search','query':'new'})==('read',u)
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
