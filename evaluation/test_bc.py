"""Offline checks with synthetic data only."""
from types import SimpleNamespace
from compare_bc import Tree,Trace,EndResearch,unverified_urls
from research_tools import Research
from review_bc import metrics

class Window:
    def __init__(self):self.n=0
    def request(self,kind,value,blocked):
        self.n+=1
        if kind=='search':return 'loaded','https://www.bing.com/search','',[
            ('https://www.python.org/','Python'),('https://www.python.org/?utm_source=x','Python')]
        return 'loaded',value,'Evidence about Python in a public page.',[]

def checks():
    t=Tree();pages={'S2':('https://www.python.org/','evidence')}
    t.update({'add':[{'name':'source'},{'name':'detail','parent':1}],
              'done':[{'id':1,'fact':'unknown','sources':['S1']}]},pages)
    assert t.pending()==[1,2]
    t.update({'done':[{'id':1,'fact':'known','sources':['S2']}]},pages)
    assert t.pending()==[2]
    w=Window()
    r=Research('Python',dict(arm='test',pos=0,observations=[]),lambda:None,w)
    try:
        a=r.execute('search','python')
        assert len(a['links'])==1
        assert r.execute('links','python')['links']==a['links']
        assert r.execute('read','1')['status']=='loaded'
        assert r.execute('read','1')['status']=='duplicate'
        assert r.execute('find','Python')['matches'] and w.n==2
        assert unverified_urls('https://www.python.org/ https://example.org/x.',r)==['https://example.org/x']
        for _ in range(4):r.execute('read','1')
        assert r.stop=='no_new_sources'
        stub=SimpleNamespace(halt=lambda:bool(r.stop))
        try:Trace.begin(stub,None)
        except EndResearch:pass
        else:raise AssertionError('missing stop signal')
    finally:r.close()
    assert metrics(dict(calls=[dict(usage=dict(input_tokens=11,output_tokens=2))],
        events=[dict(usage=dict(prompt_tokens=15,completion_tokens=3,prompt_tokens_details=dict(cached_tokens=5)))]))==[11,2,15,3,5]
    print('PASS: tree, evidence, lookup, deduplication, stop and usage')
if __name__=='__main__':checks()
