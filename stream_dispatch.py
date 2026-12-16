"""One speculative slot. All signals and callbacks run on Live's Qt thread."""
import json
import re
from PySide6.QtCore import QTimer


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError('duplicate key')
    return dict(pairs)


def validated(item):
    try:
        raw = item['arguments']
        args = json.loads(raw, object_pairs_hook=unique) if isinstance(raw, str) else raw
        if not isinstance(args, dict) or set(args) != {'target'}:
            return
        value = args['target']
        if not isinstance(value, str) or not value.strip() or len(value) > 400:
            return
        if item['name'] == 'local_calc':
            from datetime import date
            fields = value.split()
            if len(fields) == 3 and fields[0] in ('日期', '间隔'):
                date.fromisoformat(fields[1])
                if fields[0] == '间隔':
                    date.fromisoformat(fields[2])
                elif not re.fullmatch(r'[+-]?\d{1,5}', fields[2]):
                    return
                return value
            if value.startswith('比价 '):
                return value
        elif item['name'] == 'browser_open':
            from navigation import safe
            from web_actions import target
            url = target(value, None)
            if url and safe(url) and not value.startswith('打开链接 '):
                return value
    except (KeyError, ValueError, TypeError, RecursionError):
        pass


class Stream:
    def __init__(self, live):
        self.q = live
        self.retired = set()
        self.reset()

    def reset(self):
        if getattr(self, 'rid', None):
            self.retired.add(self.rid)
        self.rid = self.first = self.early = self.result = None
        self.queue = []
        self.done = False
        self.epoch = object()

    def event(self, e):
        q = self.q
        t = e['type']
        r = e.get('response', {})
        if t == 'response.created':
            rid = r.get('id')
            if rid and (rid in self.retired or rid == self.rid):
                return True
            if q.pending or self.queue or self.early and not self.done:
                q.cut()
            self.reset()
            self.rid = rid
            return False
        if q.ignore:
            return False
        if e.get('response_id') in self.retired:
            return True
        if t == 'response.done':
            if r.get('id') in self.retired or (self.rid and r.get('id') != self.rid):
                return True
            if self.done:
                return True
            self.done = True
            if r.get('status', 'completed') != 'completed':
                q.cut()
                return False
            calls = [i for i in r.get('output', []) if i.get('type') == 'function_call']
            if self.early and (not calls or any(calls[0].get(k) != v for k,v in self.early.items())):
                q.cut()
                return True
            if not calls:
                return False
            if q.transcript:
                q.turn.emit('assistant', q.transcript[:600])
            self.queue = calls
            if self.result is not None:
                q.output(self.early['call_id'], self.result)
            self.advance()
            return True
        if not self.rid or self.done or e.get('response_id') != self.rid or e.get('output_index') != 0:
            return False
        if t == 'response.output_item.added' and self.first is None:
            self.first = e['item']
        if t != 'response.function_call_arguments.done' or not self.first or q.pending or self.early:
            return False
        item = self.first
        cid = e.get('call_id')
        if (item.get('type') != 'function_call' or not item.get('id')
                or item['id'] != e.get('item_id') or not isinstance(cid, str) or not cid
                or cid in q.seen or item.get('call_id') != cid or item.get('name') != e.get('name')):
            return False
        value = validated(e)
        if not value:
            return False
        if e['name'] == 'local_calc' and value.startswith('比价 '):
            return False
        if e['name'] == 'browser_open':
            from web_actions import target
            url = target(value, None)
            owner = q.parent()
            if owner and hasattr(owner, 'w') and owner.w.web.page().isLoading():
                return False
            if q.sources.blocked or not (url.toString().rstrip('/') in {
                    'https://www.bing.com', 'https://www.baidu.com', 'https://example.com'}
                    or re.fullmatch(r'(?:百度|必应)?\s*搜索\s+[^\r\n]+', value)):
                return False
        self.early = {k:e[k] for k in ('name','arguments','call_id')}
        q.dispatch(dict(self.early, type='function_call'))
        return False

    def answer(self, cid, result):
        if not self.done:
            self.result = result
        else:
            self.q.output(cid, result)
            epoch = self.epoch
            QTimer.singleShot(0, lambda: self.advance() if epoch is self.epoch else None)

    def advance(self):
        q = self.q
        if not q.active or q.ignore or q.pending:
            return
        while self.queue:
            item = self.queue.pop(0)
            cid = item.get('call_id')
            if not isinstance(cid, str) or not cid or cid in q.seen:
                continue
            if item.get('name') in ('local_calc','browser_open') and not validated(item):
                q.seen.add(cid)
                q.output(cid, dict(status='invalid_arguments'))
                continue
            q.dispatch(item)
            if q.pending or not q.active or item.get('name') in (
                    'local_calc','browser_open','browser_control','browser_inspect','browser_follow','xunye_read_fields'):
                return
        self.queue = []
        q.send('response.create')
