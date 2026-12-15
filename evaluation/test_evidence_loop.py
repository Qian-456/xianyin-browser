import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from evidence_loop import research,STEP,actions,normalize,requirements
from evidence_loop import setup, ready, record, excerpts, repeated
from compact_loop import page_key,query_key


class EvidenceTest(unittest.TestCase):
    def test_measures_and_duplicate_chunks(self):
        body='rowing club race schedule '.ljust(350)+'rowing race finish 1:23:42 '+('x'*360)
        pages={'A':('u',body),'B':('v',body)}
        doc=excerpts(pages,'rowing club race time schedule',380,numeric=True)
        self.assertIn('1:23:42',doc['A'][1])
        self.assertLessEqual(len(doc['A'][1]),380)
        wider=excerpts(pages,'rowing race time',1140,numeric=True)
        self.assertEqual(sum(text.count('1:23:42') for _,text in wider.values()),1)
        pages['C']=('y','rowing race club 30 km 2 min '.ljust(350)*15)
        text=' '.join(x for _,x in excerpts(pages,'rowing race distance and time',1140,numeric=True).values())
        self.assertIn('30 km',text)
        self.assertIn('1:23:42',text)

    def test_final_read(self):
        from evidence_loop import final_read
        from requested_source import Source
        candidate=('https://stats.example.org/survey','Regional museum attendance')
        last=dict(action='search',value='museum attendance site:example.org',
                  links=[candidate],result=dict(status='loaded',links=[[3,'host','label']]))
        tools=SimpleNamespace(log={'observations':[last]},stop='',pages={},links={3:candidate},
                              goal='Find regional museum attendance',blocked=set(),seen=set())
        self.assertEqual(final_read(tools,None),3)
        self.assertIsNone(final_read(tools,Source('different.org')))
        tools.stop='user_required'
        self.assertIsNone(final_read(tools,None))
        tools.stop=''
        tools.blocked={'example.org'}
        self.assertIsNone(final_read(tools,None))
        tools.blocked.clear()
        last['links']=[]
        self.assertIsNone(final_read(tools,None))
        last['links']=[candidate]
        tools.seen.add(('read',page_key(candidate[0])))
        self.assertIsNone(final_read(tools,None))

    def test_source_scope_and_history(self):
        from source_choices import pool
        links={1:('https://docs.example.org/index','museum index'),
               2:('https://example.org.invalid/museum','museum history'),
               3:('https://example.org/search/early-modern-museum-history','history'),
               4:('https://example.org/old','museum history')}
        obs=[dict(action='search',value='site:example.org early modern museum history',links=[links[2]])]
        tools=SimpleNamespace(log=dict(observations=obs),goal='early modern museum history',
            links=links,blocked=set(),seen={('read',page_key(links[4][0]))})
        self.assertEqual([x[0] for x in pool(tools,'museum')],[1])
        tools.blocked={'example.org'}
        self.assertEqual(pool(tools,'museum'),[])

    def test_compatibility(self):
        self.assertEqual(actions(dict(read=9),False),[dict(kind='read',value=9)])
        self.assertEqual(actions(dict(read=9,search='other'),False),[])
        self.assertEqual(actions(dict(submit=7),False),[])
        self.assertEqual(requirements(dict(plan=[dict(name='target')])),[dict(name='target')])
        nested=dict(needs=[dict(kind='read',value=7)])
        for packet in (nested,dict(operation='read',value=7),dict(operation=dict(kind='read',value=7))):
            self.assertEqual(normalize(actions(packet,True)[0],''),('read','7'))
        self.assertEqual(actions(nested,False),[])
        with self.assertRaises(ValueError):normalize(actions(dict(operation='write',value='x'),False)[0],'')
        self.assertEqual(setup([dict(name='a'),dict(name='b',after=['a'])])[2]['after'],[1])

    def test_delta_loop(self):
        for ranked in (True,False):
            with self.subTest(ranked=ranked):self.check_delta_loop(ranked)

    def check_delta_loop(self,ranked):
        tools=SimpleNamespace(goal='Name the inventor',pages={},stop='',recent=[],seen=set(),blocked=set(),log={'observations':[]},
                              links={1:('https://example.org','inventor article')},search_run=0)
        def execute(kind,value):
            if kind=='read':
                tools.seen.add(('read',page_key(tools.links[int(value)][0])))
                tools.pages['S1']=('https://example.org','inventor cited by the museum')
                return dict(id='S1',status='loaded')
            return dict(matches=[])
        tools.execute=Mock(side_effect=execute)
        tools.menu=Mock(return_value=[])
        trace=SimpleNamespace(data={},ask=Mock(side_effect=[
            dict(needs=[dict(name='inventor')],ops=[dict(kind='read',value='1')]),
            dict(kind='find',value='museum'),
            dict(finish=True,quotes=[dict(id=1,source='S1',quote='inventor cited')]),
            dict(answer='unknown',support=['S1'],missing=['name'])]))
        result=research(tools,trace,{},None,ranked=ranked)
        self.assertEqual(result['status'],'partial')
        self.assertEqual(tools.execute.call_count,2)
        self.assertTrue(trace.ask.call_args_list[1].args[0].startswith(STEP))
        self.assertEqual(trace.ask.call_args_list[1].args[1]['choices'],[])
        self.assertEqual(trace.data['tree'][1]['source'],'S1')

    def test_dependencies(self):
        g=setup([{'name':'identity','after':[2]}, {'name':'value','after':[1]}, {'name':'another clue'}])
        self.assertEqual(ready(g,set()),[1,3])
        self.assertEqual(ready(g,{1}),[3])
        pages={'S1':('https://example.org','identity ABC')}
        for s,q in [('S2','ABC'),('S1','xyz')]:
            record(g,[dict(id=1,source=s,quote=q)],pages)
            self.assertEqual(ready(g,set()),[1,3])
        record(g,[dict(id=1,source='S1',quote='ABC')],pages)
        self.assertEqual(ready(g,set()),[2,3])

    def test_relevance(self):
        pages={'S1':('url','irrelevant '*1000+' historical attendance revenue')}
        out=excerpts(pages,'attendance revenue',380)
        self.assertIn('attendance',out['S1'][1])

    def test_duplicates(self):
        url='https://example.org/doc'
        tools=SimpleNamespace(links={1:(url,'label')},seen={('read',page_key(url)),('search',query_key('some words'))},search_run=0)
        self.assertTrue(repeated(tools,'read','1'))
        self.assertTrue(repeated(tools,'read','9'))
        self.assertTrue(repeated(tools,'search','some words'))
        self.assertFalse(repeated(tools,'search','more detail'))
        tools.search_run=2
        self.assertTrue(repeated(tools,'search','more detail'))


if __name__=='__main__':
    unittest.main()
