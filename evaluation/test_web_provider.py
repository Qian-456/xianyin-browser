import threading
import unittest
from unittest.mock import Mock, patch
from web_provider import SearchWindow, fetch


class SearchTest(unittest.TestCase):
    def test_single(self):
        w = Mock()
        with patch('web_provider.fetch', return_value=[]):
            engine = SearchWindow(w, 'qwen', {})
            self.assertEqual(engine.request('search', 'test', set())[0], 'empty')
            w.request.assert_not_called()
            engine.request('read', 'https://example.org/', set())
            w.request.assert_called_once()

    def test_parallel(self):
        started, release = threading.Event(), threading.Event()
        def cloud(*args):
            started.set()
            self.assertTrue(release.wait(3))
            return [('https://example.org/', 'cloud')]
        def local(*args):
            self.assertTrue(started.wait(3))
            release.set()
            return 'loaded', '', '', [('https://example.com/', 'local')]
        w = Mock()
        w.request.side_effect = local
        with patch('web_provider.fetch', cloud):
            self.assertEqual(len(SearchWindow(w, 'dual', {}).request('search', 'test', set())[3]), 2)

    def test_usage(self):
        record = {}
        with patch.dict('os.environ', DASHSCOPE_API_KEY='synthetic'), patch('web_provider.httpx.post') as post:
            post.return_value.json.return_value = dict(usage={'input_tokens': 8}, output={
                'search_info': {'search_results': [{'url': 'https://example.org/'}, {'url': 'file:///tmp'}]}})
            self.assertEqual(len(fetch('test', record)), 1)
            self.assertEqual(record['usage']['input_tokens'], 8)

    def test_fallback(self):
        w = Mock()
        w.request.return_value = ('loaded', '', '', [('https://example.org/', 'local')])
        with patch('web_provider.fetch', return_value=[]):
            self.assertEqual(SearchWindow(w, 'dual', {}).request('search', 'test', set()), w.request.return_value)


if __name__ == '__main__':
    unittest.main()
