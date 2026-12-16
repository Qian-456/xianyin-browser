"""Trace command names only, never argument values or page contents."""
import json
import sys
import unittest
from collections import defaultdict
from xy_catalog import COMMANDS


def main():
    hits = defaultdict(set)
    def trace(frame,event,arg):
        name = frame.f_code.co_name
        if event!='return' or name not in ('execute','dispatch'):
            return
        module = frame.f_globals.get('__name__')
        if module not in ('xy_local','xy_session'):
            return
        key = frame.f_locals.get('key')
        if key in COMMANDS:
            hits[key].add(str(arg.get('status','other') if isinstance(arg,dict) else 'no_return'))

    sys.setprofile(trace)
    try:
        if '--window' in sys.argv:
            import check_xy_web
            try:
                check_xy_web.main()
            finally:
                check_xy_web.w.shutdown()
                check_xy_web.w.close()
        else:
            names = ['test_xy','test_xy_layout','test_xy_basics','test_xy_apps',
                     'test_chrome_cli','test_chrome_web','test_xy_tabs','test_feedback_cli']
            suite = unittest.defaultTestLoader.loadTestsFromNames(names)
            if not unittest.TextTestRunner().run(suite).wasSuccessful():
                raise SystemExit(1)
    finally:
        sys.setprofile(None)
    print(json.dumps({k:sorted(v) for k,v in sorted(hits.items())}))


if __name__=='__main__':
    main()
