"""Offline cross-domain fixtures. No task data or credentials."""
from capabilities import normalize,describe,anchored,merge_academic_sources
from specialists import route_miles,route_limit,check_answer,is_challenge,papers
from types import SimpleNamespace

def checks():
    assert normalize(dict(tool='near',query='coffee'), 'nearby cafés')==('nearby','coffee')
    assert normalize(dict(kind='open_link',id=9),'compare products')==('read','9')
    assert normalize(dict(kind='directions',value={'origin':'x','destination':'y'}),'route')==('drive','x|y')
    assert 'drive' not in describe('search a book')
    for op in [dict(kind='submit',value='1'),dict(kind='read',value='https://untrusted.example'),dict(kind='drive',value='no endpoint')]:
        try:normalize(op,'route')
        except ValueError:pass
        else:raise AssertionError(op)
    pages={'S1':('https://example.org/a','Oak table 28 USD'),'S2':('https://example.org/b','Pine chair 61 USD')}
    assert anchored(dict(sources=['S1'],fact='Oak table 28 USD'),pages)
    assert not anchored(dict(sources=['S1'],fact='Oak table 61 USD'),pages)
    assert not anchored(dict(sources=['S9'],fact='Oak table 28 USD'),pages)
    assert not anchored(dict(sources=['S1'],fact='Oak table 28 USD https://example.org/b'),pages)
    assert is_challenge('https://example.org/challenge?redirect=/docs')
    assert route_limit('within a mile')==1 and route_limit('within 2 km')>1
    assert route_miles('4 min 0.7 mi via North. 6 min 1.2 miles')==[0.7,1.2]
    assert not route_miles('0.4 mi away')
    td=SimpleNamespace(pages=pages,goal='compare prices',log={'observations':[]})
    answer=check_answer(dict(answer='https://example.org/c'),td)
    assert not answer['answer'] and answer['rejected_draft']
    td.goal='driving distance within 2 km'
    assert not check_answer(dict(answer='0.8 km'),td)['answer']
    publication=dict(title='Designing Useful Databases',track='main',status='Poster',author='A Person',abstract='database design',
        reviewers='r1;r2',recommendation='5;8',site='https://example.org/p',openreview='https://example.org/f')
    row=papers([publication,dict(publication,track='workshop')],'database design')
    assert len(row)==1 and row[0]['recommendations']=={'r1':'5','r2':'8'}
    assert not merge_academic_sources(td,dict(record=row[0]))
    assert not papers([dict(publication,status='Reject')],'database design')
    print('PASS: aliases, scope, product prices, evidence URLs, directions, paper selection and reviewer alignment')
if __name__=='__main__':checks()
