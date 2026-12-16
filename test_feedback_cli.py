import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.feedback_cli import infer, inspect_parser


class FeedbackTests(unittest.TestCase):
    def test_static_only(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'example.py'
            path.write_text("""import argparse
raise RuntimeError('must never execute')
p = argparse.ArgumentParser()
sub = p.add_subparsers()
show = sub.add_parser('inspect')
show.add_argument('--json', action='store_true')
""", encoding='utf8')
            self.assertEqual(inspect_parser(path), {'inspect':['--json']})

    def test_generalize(self):
        def sample(size):
            return infer('{"extra":true}',json.dumps({'extra':True, 'editor.fontSize':size}))
        first = sample(18)
        self.assertEqual(first['status'], 'verified')
        self.assertEqual(first, sample(24))
        from xy import request
        with TemporaryDirectory() as folder:
            source = Path(folder)/'other.json'
            source.write_text('{"keep":"yes","editor.fontSize":11}')
            params = {'$root':folder, '$src':source.name, '$dst':'copy.json', '$value':'21'}
            reply = request([params.get(t, t) for t in first['template']])
            self.assertEqual(reply['status'], 'verified')
            self.assertEqual(json.loads((Path(folder)/'copy.json').read_text()),
                             {'keep':'yes','editor.fontSize':21})
            self.assertEqual(json.loads(source.read_text())['editor.fontSize'], 11)
        self.assertNotIn('18', str(first))
        self.assertEqual(sample(99)['status'], 'rejected')

    def test_types(self):
        for key, value in [('editor.wordWrap', 'on'), ('editor.minimap.enabled', False)]:
            self.assertEqual(infer('{}', json.dumps({key:value}))['status'], 'verified')
        self.assertEqual(infer('{}','{"editor.fontSize":"18"}')['status'], 'mismatch')
        self.assertEqual(infer('{"editor.minimap.enabled":1}',
                               '{"editor.minimap.enabled":true}')['status'], 'verified')

    def test_refuse(self):
        for old, new, status in [
            ('{}','{}','unchanged'), ('{"x":0}','{}','unsupported'),
            ('{}','{"x":1,"y":2}','ambiguous'), ('{}','{"x":1,"x":2}','invalid'),
            ('{}','{"unknown":"private"}','rejected'), ('{}','{"x":NaN}','invalid')]:
            self.assertEqual(infer(old,new), {'status':status})
