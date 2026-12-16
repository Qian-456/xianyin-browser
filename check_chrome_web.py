"""Opt-in Chrome UIA test. Use a dedicated Chrome window on the Selenium demo."""
import argparse
import time

from xy import request

URL = 'https://www.selenium.dev/selenium/web/web-form.html'


def run(window):
    def call(op, *args, expected='verified', changed=None):
        start = time.perf_counter()
        result = request(['assistant','chrome',op,'--window',str(window),*args])
        print(op,result.get('status'),result.get('changed'),round((time.perf_counter()-start)*1000))
        if result.get('status')!=expected or (changed is not None and result.get('changed')!=changed):
            raise RuntimeError(result.get('reason','unexpected_state'))
        return result

    info = call('current',expected='ok')
    if info['host']!='www.selenium.dev' or info['page_title']!='Web form':
        raise RuntimeError('select_demo_only')
    fields = call('controls','--host',info['host'],'--confirm','READ',expected='ok')
    if not any(row['field']=='#my-text-id' for row in fields['items']):
        raise RuntimeError('demo_changed')
    def apply(leaf,field,value=None,**checks):
        call(leaf,'--url',URL,'--confirm','APPLY','--field',field,
             *(['--value',value] if value else []),**checks)
    apply('fill','#my-text-id','弦音 Chrome 表单测试')
    apply('fill','#my-text-id','禁止覆盖',expected='blocked')
    apply('toggle','#my-check-2','on')
    apply('toggle','#my-check-2','on',changed=False)
    apply('radio','#my-radio-2')
    apply('choose','Dropdown (select)','Two')
    apply('fill','#my-text-id','弦音 Chrome 表单测试',changed=False)
    call('read','--host','example.org','--confirm','READ',expected='blocked')


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--window',type=int,required=True)
    parser.add_argument('--demo-form',action='store_true',required=True)
    run(parser.parse_args().window)
