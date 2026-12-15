"""No network. Delayed callbacks must not stall or replace foreground evidence."""
from todo_lane import Ticket, TodoLane
from time import perf_counter
from queue import Queue
from threading import Timer
import sys

def check(delay):
    lane=TodoLane()
    scope=Ticket('task',1,7)
    lane.reset(scope)
    permitted={'search','price','rating'}
    old=lane.request()
    latest=lane.request()
    assert not lane.merge(old,['search'],permitted)
    assert lane.verified(scope,'search')
    assert lane.merge(latest,['search','price','price'],permitted)
    assert lane.pending==('price',)
    assert not lane.merge(latest,['rating'],permitted)
    assert not lane.merge(lane.request(),['submit'],permitted)
    assert lane.pending==('price',)
    start=perf_counter()
    token=lane.request()
    mailbox=Queue()
    sender=Timer(delay,mailbox.put,args=((token,['search','rating']),))
    sender.start()
    assert lane.verified(scope,'price')
    progress=perf_counter()-start
    lane.reset(Ticket('task',2,7))
    assert not lane.verified(scope,'rating')
    token,steps=mailbox.get(timeout=delay+2)
    assert not lane.merge(token,steps,permitted)
    assert not lane.pending
    assert progress<0.5
    print('foreground_ms',round(progress*1000),'late_ms',round((perf_counter()-start)*1000),'stale_ignored',True)

if __name__=='__main__':
    check(22 if '--slow' in sys.argv else .05)
