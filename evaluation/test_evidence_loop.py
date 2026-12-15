import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from evidence_loop import research,STEP,actions,normalize,requirements
from evidence_loop import setup, ready, record, excerpts, repeated
from compact_loop import page_key,query_key


class EvidenceTest(unittest.TestCase):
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
        tools=SimpleNamespace(goal='Name the inventor',pages={},stop='',recent=[],seen=set(),log={'observations':[]},
                              links={1:('https://example.org','article')},search_run=0)
        def execute(kind,value):
            if kind=='read':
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
        result=research(tools,trace,{},None)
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
