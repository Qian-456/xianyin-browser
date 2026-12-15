import unittest
from types import SimpleNamespace
from requested_source import requested,choose,evidence,verify,page_key,first_title,concise


class RequestedSourceTests(unittest.TestCase):
    def test_query_selection(self):
        self.assertEqual(first_title('Check the Library page on the Blue Bird for dates.'),'Library Blue Bird')
        self.assertIsNone(first_title('Use some public source.'))
        self.assertEqual(concise('first and second'),'first and second')
        self.assertLessEqual(len(concise('article year research findings '*10)),120)
        for suffix in (' https://example.org', ' user@host', ' password',' token=abc',' 验证码'):
            q='article year research findings '*10+suffix
            self.assertEqual(concise(q),q)

    def test_host(self):
        rule=requested('Use the statistics from data.example.org.')
        self.assertTrue(rule.matches('https://data.example.org/report'))
        for url in ('https://example.org','https://data.example.org.fake.com/',
                    'https://data.example.org@fake.org','http://data.example.org/'):
            self.assertFalse(rule.matches(url))

    def test_title(self):
        rule=requested('Use the Library page for the Blue Bird when estimating.')
        url='https://en.library.org/wiki/Blue_Bird'
        self.assertTrue(rule.matches(url))
        self.assertFalse(rule.matches(url+'_range'))
        self.assertFalse(rule.matches('https://library.org.other.org/wiki/Blue_Bird'))
        t=SimpleNamespace(goal='Blue Bird',links={4:(url,'Blue Bird')},blocked=set(),seen=set(),pages={})
        self.assertEqual(choose(rule,t),4)
        t.blocked={'library.org'}
        self.assertIsNone(choose(rule,t))
        t.blocked=set()
        t.seen.add(('read',page_key(url)))
        self.assertIsNone(choose(rule,t))
        self.assertIsNone(requested('How far can a bird travel?'))

    def test_source_quote(self):
        goal='According to Bird Watch, how many nests were counted?'
        pages={'S4':('https://birdwatch.org/study','The observers reported 43 nests.')}
        matched=evidence(requested(goal),pages,goal)
        result=dict(answer='43',support=['S4'],source_quote='reported 43 nests')
        self.assertEqual(verify(result,matched,pages)['answer'],'43')
        self.assertFalse(verify(result,{},pages)['answer'])
        self.assertFalse(verify(dict(result,source_quote='reported 97 nests'),matched,pages)['answer'])

if __name__=='__main__':unittest.main()
