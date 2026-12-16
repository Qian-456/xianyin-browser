"""Read-only alternatives for a single Qwen user utterance."""
import re
from urllib.parse import unquote
from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor
from public_queries import public_goal, public_url, PINNED, PRIVATE


def site(host):
    # Conservative grouping also rejects sibling subdomains and aliases.
    return '.'.join(host.lower().rstrip('.').split('.')[-2:])


class RestrictedSites(QWebEngineUrlRequestInterceptor):
    def __init__(self, profile, blocked):
        super().__init__(profile)
        self.blocked = blocked

    def interceptRequest(self, info):
        if site(info.requestUrl().host()) in self.blocked:
            info.block(True)


class VoiceSources:
    def __init__(self):
        self.reset()

    def reset(self):
        self.item = self.view = None
        self.last_search = None
        self.goal = self.requested = self.query = ''
        self.blocked = set()
        self.remaining = 2
        self.handoff = False

    def search_target(self,target):
        match = re.fullmatch(r'((?:必应|百度|谷歌|(?i:google))?\s*搜索\s+)(.+)',target.strip())
        if not match:
            return target
        from voice_continuation import terms
        query = match[2].strip()
        if '黑客松' in self.goal or ('黑克松' in self.goal and re.search('比赛|活动|赛事|报名',self.goal)):
            query = terms(query)
            if self.goal.strip(' 。？！')=='黑客松' and query in '黑客松':
                query='黑客松'
        if self.blocked and self.query:
            query = self.query
        elif not self.blocked:
            # Restore only a missing prefix of an explicit public search request.
            goal = self.goal.strip(' 。！？!?')
            direct = re.fullmatch(r'(?:请|帮我|麻烦|你|给我)*(?:搜索一下|搜索|搜一下|搜|查一下|查询)\s*(.+)',goal)
            if direct and not PRIVATE.search(goal) and not PINNED.search(goal):
                full = direct[1].strip()
                if (len(query)>=2 and len(full)<=160 and full.endswith(query)
                        and not re.search(r'[，。！？,;；?&#]',full)):
                    query = full
            self.query = query if not PRIVATE.search(query) else ''
        return match[1]+query

    def blocked_result(self, view, reason):
        self.view = view
        url = view.url()
        self.blocked.update(filter(bool, (site(url.host()), self.requested)))
        goal = self.goal.strip()
        from web_actions import SITES
        locked = re.search(r'当前|这个页|此页|原站|本站|这家|账户|个人|支付|购买|预订|预定|发送|填写|修改|操作|取消|注册|打开|访问|不许|不要|不能|不可以|只从|仅从|限定|必须|通过|(?:在|从|到).{1,16}(?:查|找|搜)',goal)
        if (reason not in ('challenge','denied') or not self.remaining or self.handoff
                or not public_url(url.toString()) or not public_goal(goal) or PINNED.search(goal)
                or locked or any(k in goal.lower() for k in SITES)):
            self.handoff = True
            return None
        return dict(status='alternative_available',reason=reason,excluded=sorted(self.blocked),
                    remaining=self.remaining)

    def allowed(self, view, url, target):
        if self.handoff or not self.remaining or self.view is not view or not url:
            return False
        if not public_url(url.toString()) or site(url.host()) in self.blocked:
            return False
        if PRIVATE.search(unquote(url.toString())) or re.search('账户|支付|购买|注册',target):
            return False
        return not url.hasQuery() or bool(re.fullmatch(r'(?:必应|百度|谷歌|(?i:google))\s*搜索\s+[^?&#]+',target))

    def open_tab(self, pages):
        self.remaining -= 1
        self.view = pages.add(start=False, research=True)
        profile = self.view.page().profile()
        self.view.voice_filter = RestrictedSites(profile, self.blocked)
        profile.setUrlRequestInterceptor(self.view.voice_filter)
