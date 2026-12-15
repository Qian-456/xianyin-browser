"""Opt-in BU read-only search providers. Search hits never become page evidence."""
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
import os
import time
import httpx

ENDPOINT = 'https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation'


def fetch(query, record):
    start = time.monotonic()
    try:
        params = dict(result_format='message', enable_thinking=False, max_tokens=12,
                      temperature=0, enable_search=True,
                      search_options=dict(forced_search=True, enable_source=True,
                                          search_strategy='turbo'))
        res = httpx.post(ENDPOINT, timeout=25, trust_env=False,
                         headers={'Authorization': 'Bearer ' + os.environ['DASHSCOPE_API_KEY']},
                         json=dict(model='qwen-plus', parameters=params,
                                   input=dict(messages=[dict(role='user', content=query)])))
        record['http'] = res.status_code
        res.raise_for_status()
        data = res.json()
        record['usage'] = data.get('usage', {})
        rows = data['output'].get('search_info', {}).get('search_results', [])
        hits = [(r['url'], str(r.get('title') or '')[:180]) for r in rows
                if isinstance(r, dict) and isinstance(r.get('url'), str)
                and r['url'].startswith('https://')]
        record['hits'] = len(hits)
        return hits
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError) as exc:
        record['error'] = type(exc).__name__
        return []
    finally:
        record['seconds'] = round(time.monotonic() - start, 3)


class SearchWindow:
    def __init__(self, window, mode, log):
        if mode not in ('qwen', 'dual'):
            raise ValueError('invalid search mode')
        self.window, self.mode = window, mode
        log['provider'] = mode
        self.requests = log['web_search'] = []

    def request(self, kind, value, blocked):
        if kind != 'search':
            return self.window.request(kind, value, blocked)
        record = {}
        self.requests.append(record)
        if self.mode == 'qwen':
            hits = fetch(value, record)
            return ('loaded' if hits else 'empty', ENDPOINT, '', hits)
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(fetch, value, record)
            try:
                state, url, text, bing = self.window.request(kind, value, blocked)
            except Exception as exc:
                state, url, text, bing = type(exc).__name__, '', '', []
            record.update(bing_state=state, bing_hits=len(bing))
            hits = future.result()
        if not hits:
            return state, url, text, bing
        # Research.perform applies public_url, deduplicates and ranks all candidates.
        merged = [hit for pair in zip_longest(bing, hits) for hit in pair if hit]
        return 'loaded', url, text, merged
