import unittest
from quantity_checks import interval,scaled,checked

class Checks(unittest.TestCase):
    def test_early_chart(self):
        from quantity_checks import early_interval
        from requested_source import requested
        q='According to Metro Watch, how many years to increase by 9 percentage points from 32% for urban commuters?'
        pages={'A':('https://metrowatch.org/chart','Urban commuters 2002 2008 2011 32% 41% 51%')}
        rule=requested(q)
        self.assertEqual(early_interval(q,rule,pages)['answer'],'6')
        self.assertIsNone(early_interval(q,None,pages))
        self.assertIsNone(early_interval(q+' Also explain.',rule,pages))
        self.assertIsNone(early_interval(q.replace('urban','rural'),rule,pages))
        self.assertIsNone(early_interval(q,rule,dict(pages,B=pages['A'])))
        self.assertIsNone(early_interval(q,rule,{'A':('https://another.org',pages['A'][1])}))

    def test_chart(self):
        pages={'S4':('url','2001 2003 2008 70% 63% 75%')}
        q='How many years to change by 7 percentage points from 70%?'
        self.assertEqual(interval(q,pages)['answer'],'2')
        self.assertIsNone(interval(q.replace('change','increase'),pages))
        self.assertIsNone(interval(q,dict(pages,S5=pages['S4'])))
        self.assertIsNone(interval(q,{'S1':('url','2001 2003 2008 70% 63%')}))
        self.assertIsNone(interval(q.replace('change','relative change'),pages))

    def test_scale(self):
        q='How many million tonnes? Round to the nearest 1,000,000 tonnes.'
        r=dict(answer='9000000',support=['S1'],work='rounded to 9,000,000 tonnes')
        pages={'S1':('url','evidence')}
        self.assertEqual(scaled(q,r,pages)['answer'],'9')
        self.assertEqual(scaled(q,dict(r,work='8942000 tonnes. Round to nearest 1000000 → 9000000'),pages)['answer'],'9')
        self.assertIsNone(scaled(q,dict(r,work='5900000 tonnes. Round to nearest 1000000 → 9000000'),pages))
        self.assertIsNone(scaled(q,dict(r,answer='9'),pages))
        self.assertIsNone(scaled(q,dict(r,work='9000000 million tonnes'),pages))
        self.assertIsNone(scaled(q,dict(r,missing=['data']),pages))
        self.assertIs(checked('What is the total?',r,pages),r)

if __name__=='__main__':unittest.main()
