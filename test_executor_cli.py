import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xianyin_cli import execute


class ExecutorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root/'a.txt').write_bytes(b'original')

    def run_ops(self, *ops):
        return execute(self.root, {'actions': list(ops)})

    def test_reject_escape_and_overwrite(self):
        for name in ('../unsafe', 'C:/abs', '//share', 'aux.txt', 'a.txt:stream', 'a.txt'):
            result = self.run_ops(dict(op='copy', src='a.txt', dst=name))
            self.assertTrue(result['error'])
        self.assertEqual((self.root/'a.txt').read_bytes(), b'original')

    def test_partial_failure(self):
        result = self.run_ops(dict(op='mkdir', dst='a/b'), dict(op='shell', dst='x'),
                              dict(op='move', src='a.txt', dst='b'))
        self.assertEqual(result['completed'], 1)
        self.assertTrue((self.root/'a/b').is_dir())
        self.assertFalse((self.root/'b').exists())

    def test_readback(self):
        result = self.run_ops(dict(op='zip', files=['a.txt'], dst='a.zip'))
        self.assertIn(['a.txt'], [r.get('members') for r in result['state']])

    def test_empty_stop_recheck(self):
        from evaluation.file_planner import solve
        def fake(arm, data):
            actions = []
            if 'review' in json.loads(data)['observation']:
                actions = [dict(op='move', src='a.txt', dst='b.txt')]
            return json.dumps(dict(done=True, actions=actions)), {}, arm
        result = solve(self.root, 'Rename a to b', '/', 'plus', planner=fake)
        self.assertEqual(len(result['steps']), 2)
        self.assertIn('initial_ms', result)
        for step in result['steps']:
            self.assertTrue({'planner_ms', 'cli_ms'} <= step['timing'].keys())
        self.assertEqual((self.root/'b.txt').read_bytes(), b'original')

    def test_secondary_only_after_no_change(self):
        from evaluation.file_planner import solve
        calls = []
        def fake(arm, data):
            calls.append(arm)
            return '{"actions":[],"done":true}', {}, arm
        result = solve(self.root, 'Review', '/', 'rt', planner=fake, fallback='plus')
        self.assertEqual(calls, ['rt', 'plus'])
        self.assertEqual(result['reason'], 'repeated_plan')

    def test_stream_requires_usage_and_keeps_only_answer(self):
        from evaluation.file_planner import read_stream
        events = [
            b'data: {"model":"sample","choices":[{"delta":{"reasoning_content":"ignored"}}]}',
            b'data: {"choices":[{"delta":{"content":"{}"}}]}',
            b'data: {"choices":[],"usage":{"total_tokens":7}}',
            b'data: [DONE]',
        ]
        marks = []
        self.assertEqual(read_stream(events, mark=marks.append), ('{}', {'total_tokens': 7}, 'sample'))
        self.assertEqual(marks, ['first_reasoning_ms', 'first_answer_ms'])
        with self.assertRaises(RuntimeError):
            read_stream(events[:2])


if __name__ == '__main__':
    unittest.main()
