from plan_overlap import Overlap, Scope

def test_invalidations():
    task=Scope(1,3,'https://example.org/',1)
    slot=Overlap()
    callbacks=[]
    aborted=[]
    def request(cb):
        callbacks.append(cb)
        return lambda:aborted.append(1)
    slot.start(task,request)
    slot.invalidate()
    callbacks[0]('price_min')
    assert slot.value is None and aborted==[1]
    slot.start(task,request)
    slot.start(task,request)
    callbacks[-2]('price_min')
    assert slot.value is None and len(aborted)==2
    callbacks[-1]('rating_max')
    assert slot.consume(task,'loaded',{'rating_max'})=='rating_max'
    assert slot.consume(task,'loaded',{'rating_max'}) is None
    for scope,status in [(Scope(1,4,task.target,1),'loaded'),
                         (Scope(1,3,task.target,2),'loaded'),
                         (Scope(1,3,'https://example.org/other',1),'loaded'),
                         (Scope(2,3,task.target,1),'loaded'),
                         (task,'login'),(task,'denied'),(task,'challenge')]:
        slot.start(task,request)
        callbacks[-1]('price_min')
        assert slot.consume(scope,status,{'price_min'}) is None
    slot.start(task,request)
    callbacks[-1]('submit')
    assert slot.consume(task,'loaded',{'rating_max'}) is None

if __name__=='__main__':
    test_invalidations()
    print('PASS: stale, cancelled, superseded, consumed, target, tab, task, revision, blocked, invalid action')
