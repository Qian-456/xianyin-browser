import unittest
from fact_rows import passages,check


class FactTests(unittest.TestCase):
    def test_passages(self):
        pages={'S1':('url','daily running schedule '*300+'running record of 3:55:02 in the final race')}
        rows=passages('What was the running record?',pages,420)
        self.assertLessEqual(sum(map(len,rows.values())),420)
        self.assertTrue(any('3:55:02' in t for t in rows.values()))
        for k,v in rows.items():
            sid,pos=k.split('.')
            self.assertEqual(pages[sid][1][int(pos):int(pos)+len(v)],v)

    def test_reject(self):
        rows={'S1.5':'Revenue 23,000 euros in 2017.','S2.5':'Revenue 45 euros.'}
        fact=dict(field='revenue',row='S1.5',value='23000')
        draft=dict(facts=[fact],missing=[],answer='23000')
        self.assertEqual(check(draft,rows,['S1'])['answer'],'23000')
        self.assertFalse(check(draft,rows,['S2'])['answer'])
        self.assertFalse(check(dict(draft,missing=['entity']),rows,[])['answer'])
        for value in ('23','45','17','0',''):
            self.assertFalse(check(dict(draft,facts=[dict(fact,value=value)]),rows,[])['answer'])

if __name__=='__main__':unittest.main()
