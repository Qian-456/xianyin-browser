import unittest
from types import SimpleNamespace
from evidence_loop import setup, ready, record, excerpts, repeated
from compact_loop import page_key,query_key


class EvidenceTest(unittest.TestCase):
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
