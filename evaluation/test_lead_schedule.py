import unittest
from lead_schedule import queue,update,owners,charge


class LeadTests(unittest.TestCase):
    def setUp(self):
        self.nodes={1:dict(name='regional archive',after=[]),
                    2:dict(name='festival attendance',after=[1]),
                    3:dict(name='total change',after=[2])}
        self.leads={}
        self.tries={}

    def test_no_confirmation(self):
        update(self.leads,self.nodes,1,'S1',{'S1':('url','Regional archive entries')},'regional archive')
        self.assertEqual(queue(self.nodes,set(),self.leads,self.tries),[2,1])
        self.assertNotIn('quote',self.nodes[1])
        self.assertNotIn(3,queue(self.nodes,set(),self.leads,self.tries))
        for _ in range(5):charge(self.nodes,self.tries,2)
        self.assertEqual(queue(self.nodes,set(),self.leads,self.tries),[])
        self.nodes[1]['quote']='verified'
        self.assertEqual(owners(self.nodes,2),{2})
        self.assertEqual(queue(self.nodes,set(),self.leads,self.tries),[2])

    def test_no_unrelated_lead(self):
        update(self.leads,self.nodes,1,'S1',{'S1':('url','Unrelated sports results')},'regional archive')
        self.assertEqual(self.leads,{})
        self.assertEqual(queue(self.nodes,set(),self.leads,self.tries),[1])

    def test_shared_dependencies(self):
        self.nodes[4]=dict(name='another source',after=[])
        self.nodes[3]['after'].append(4)
        charge(self.nodes,self.tries,3)
        self.assertEqual(self.tries,{1:1,4:1})
        self.assertEqual(queue(self.nodes,{1},{1:True},self.tries),[2,4])


if __name__=='__main__':unittest.main()
