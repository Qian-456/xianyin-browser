"""弦音网页任务。模型按网页证据决定下一步，验证和登录由用户处理。"""
import time

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLabel

from PySide6.QtNetwork import QNetworkAccessManager
from public_queries import public_goal, public_url, EXTRACT, snapshot
import planning_model


# 页面状态。普通浏览只判断页面是否可用，不收集表单内容。
MESSAGES = {
    'challenge': '网站要求验证，请在本页手动完成。',
    'login': '请在本页自行登录。',
    'denied': '网站拒绝了访问，已停止任务。',
}
PROBE = r"""(() => {
    const body = document.body?.innerText?.trim() || '';
    const t = (document.title + ' ' + body.slice(0,900)).toLowerCase();
    const vis = e => e.getClientRects().length && e.checkVisibility({checkVisibilityCSS:true});
    const any = s => [...document.querySelectorAll(s)].some(vis);
    if (/access denied|you don.t have (?:permission|access)|request blocked|拒绝访问|禁止访问|访问受限/.test(t))
        return {state:'denied'};
    if (/performing security verification|security check required|verify (?:that )?you(?:.re| are) (?:a )?(?:human|not a robot)|unusual traffic|just a moment\.{3}|请完成.{0,8}验证|人机验证|安全验证|验证码验证|滑动验证|正在验证您/.test(t))
        return {state:'challenge'};
    if (any('input[type=password],input[autocomplete=one-time-code]') || /^(sign in|log in|登录|请登录)(\s*[-|]|$)/i.test(document.title.trim()))
        return {state:'login'};
    if (!body) return {state:'empty'};
    /*CHECK*/
    return {found:body.length>40 && any('main,article,h1,[role=main],a[href]')};
})()"""


def origin(url):
    return url.scheme(), url.host(), url.port(443 if url.scheme() == 'https' else 80)


def classify(code, ok, data):
    state = data.get('state')
    if state in MESSAGES:
        return state
    if code == 401:
        return 'login'
    if code == 403:
        return 'denied'
    if not ok or code >= 400:
        return 'failed'
    return state or ('loaded' if data else 'empty')


class Replanner:
    def __init__(self, w, layout):
        self.w = w
        self.ticket = 0
        self.plan = self.spoken = None
        self.net = QNetworkAccessManager(w)
        self.reply = None
        self.timeout = QTimer(w, singleShot=True)
        self.timeout.timeout.connect(self.expire)

        self.banner = QWidget()
        row = QHBoxLayout(self.banner)
        row.setContentsMargins(16, 6, 12, 6)
        self.label = QLabel()
        self.label.setTextFormat(Qt.PlainText)
        self.label.setWordWrap(True)
        row.addWidget(self.label, 1)
        self.check = QPushButton('我已处理，复查')
        self.check.clicked.connect(self.resume)
        row.addWidget(self.check)
        close = QPushButton('取消任务')
        close.clicked.connect(self.cancel)
        row.addWidget(close)
        self.banner.hide()
        layout.addWidget(self.banner)

    @property
    def held(self):
        return getattr(self.w.web, 'xy_hold', False)

    def say(self, msg):
        self.w.assistant.say(msg, speak=False)
        self.w.statusBar().showMessage(msg, 8000)

    def display(self, state):
        self.label.setText(MESSAGES[state] + ' 助手已暂停，不会重放之前的操作。')
        self.check.setVisible(state != 'denied')
        self.banner.show()

    # 入口。语音必须匹配用户本轮原话，不能由网页或工具自行启动。
    def remember(self, text):
        goal = public_goal(text)
        self.spoken = (goal, time.monotonic()) if goal else None

    def voice_goal(self, target):
        spoken, self.spoken = self.spoken, None
        if spoken and time.monotonic() - spoken[1] < 20 and public_goal(target) == spoken[0]:
            return spoken[0]

    def reset_page(self):
        self.w.web.xy_hold = False
        self.banner.hide()

    def start(self, goal, cid=None):
        w = self.w
        if not w.assistant.research.isChecked() or not planning_model.api_key(w.voice.key):
            self.say('公开调研需要勾选输入框旁的「AI 调研」，并配置百炼密钥。也可直接输入「搜索 关键词」。')
            if cid:
                w.voice.voice.deliver(cid, dict(status='needs_setup'))
            return
        w.pages.add(start=False, research=True)
        if cid:
            w.voice.voice.begin(cid)
            w.voice.voice.limit = time.monotonic() + 155
            w.voice.voice.loading = True
        self.plan = goal
        self.steps = []
        self.caller = cid
        self.blocked = set()
        self.timeout.start(150000)
        self.say('开始公开调研 · ' + goal)
        self.think({})

    # 模型只提议打开公开网址、作答或停止。模型回调过期时丢弃。
    def think(self, page, retry=True):
        ticket, gen = self.ticket, self.w.gen
        def done(action):
            if ticket != self.ticket or not self.plan:
                return
            self.reply = None
            if gen != self.w.gen:
                return self.cancel()
            if retry and action.get('retry'):
                self.say('规划服务连接中断，重新连接一次。')
                return self.think(page, False)
            self.apply(action, page)
        key = planning_model.api_key(self.w.voice.key)
        self.reply = planning_model.decide(self.net, key, self.plan, self.steps, page, done)

    def apply(self, action, page):
        kind = action.get('action')
        reason = str(action.get('reason') or '没有可靠的下一步。')[:180]
        if kind == 'answer':
            answer = str(action.get('answer') or '').strip()[:900]
            quote = str(action.get('quote') or '').strip()
            if not answer or len(quote) < 4 or quote not in page.get('text',''):
                return self.finish('not_verified', '没有匹配到本页引文，未采纳模型答案。')
            url = self.w.web.url().toString()
            others = [s['host'] for s in self.steps[:-1] if s.get('excerpt') and s['host'] != self.w.web.url().host()]
            if others:
                url += '\n另查阅 · ' + '、'.join(dict.fromkeys(others))
            return self.finish('answered', answer + '\n来源 · ' + url + '\n原文 · ' + quote[:120],
                               source=self.w.web.url().host(), answer=answer)
        if kind != 'open':
            return self.finish('not_verified', '调研停止 · ' + reason)
        url = public_url(action.get('url'))
        if not url or url.host() in self.blocked or any(url.toString() in (s['url'],s.get('final')) for s in self.steps):
            return self.finish('not_verified', '下一步地址不符合只读范围、已受限或已访问，停止调研。')
        self.steps.append(dict(url=url.toString()))
        self.say(f"第 {len(self.steps)} 步 · {url.host()} · {reason}")
        self.reset_page()
        self.w.web.setUrl(url)

    def finish(self, status, msg='', **details):
        self.ticket += 1
        self.timeout.stop()
        self.plan = self.spoken = None
        if self.held and status == 'not_verified':
            self.display(self.held)
        if self.reply:
            reply, self.reply = self.reply, None
            reply.abort()
        self.w.assistant.nav_pending = False
        self.w.assistant.pending_route = None
        voice = self.w.voice.voice
        if voice.loading and voice.request:
            cid = voice.request
            voice.clear()
            voice.deliver(cid, dict(status=status, **details))
        if msg:
            self.say(msg)

    def cancel(self):
        self.banner.hide()
        self.finish('cancelled')

    def expire(self):
        self.finish('not_verified', '调研超过 150 秒，已停止。')

    # 暂停和恢复。复查只读原标签页，不能自动重放操作。
    def pause(self, view, state):
        if not self.held or view.xy_origin != origin(view.url()):
            view.xy_origin = origin(view.url())
            view.xy_until = time.monotonic() + 300
        view.xy_hold = state
        self.w.assistant.player.stop()
        self.w.assistant.manual.cancel()
        self.w.watch.setChecked(False)
        self.w.cancel()
        self.display(state)
        status = 'blocked' if state == 'denied' else 'waiting_for_user'
        self.finish(status, self.label.text(), reason=state)

    def resume(self):
        if not self.held or self.held == 'denied':
            return
        view = self.w.web
        if view.page().isLoading():
            return self.say('页面还在加载，请稍后复查。')
        if origin(view.url()) != view.xy_origin or time.monotonic() > view.xy_until:
            self.cancel()
            return self.say('站点已变更或接管已超时，请重新打开目标页。')
        self.loaded(view, view.xy_ok, True)

    # 只接受当前文档的回调，动态页面最多额外等待 2.4 秒。
    def loaded(self, view, ok, resuming=False):
        w = self.w
        if view is not w.web:
            return
        view.xy_ok = ok
        self.ticket += 1
        ticket, gen = self.ticket, w.gen
        if view.url().scheme() not in ('http', 'https'):
            if self.plan:
                self.cancel()
            self.reset_page()
            return self.dispatch(ok)

        goal = self.plan
        script = PROBE.replace('/*CHECK*/', EXTRACT if goal else '')

        def current():
            return ticket == self.ticket and view is w.web and w.gen == gen and not view.page().isLoading()

        def probe(n=0):
            if current():
                w.js(script, lambda data: got(data or {}, n))

        def got(data, n):
            if not current():
                return
            state = classify(getattr(view, 'xy_http', 0), ok, data)
            if goal and state == 'loaded' and not data.get('found'):
                state = 'missing'
            if goal and n < 6 and (state in ('empty', 'missing') or (state == 'loaded' and not n)):
                return QTimer.singleShot(400, lambda: probe(n + 1))
            self.decide(view, state, data, resuming)

        probe()

    def decide(self, view, state, data, resuming):
        if self.plan:
            if not self.steps or self.reply:
                return self.cancel()
            step = self.steps[-1]
            step.update(status=state, host=view.url().host())
            actual = view.url().toString().split('#')[0].split('?')[0]
            if actual != step['url'] and state == 'loaded' and public_url(actual):
                step['final'] = actual
            if state == 'login':
                return self.pause(view, state)
            if state in ('challenge','denied'):
                self.blocked.update([step['host'], QUrl(step['url']).host()])
                view.xy_hold = state
                view.xy_origin = origin(view.url())
                view.xy_until = time.monotonic() + 300
                self.say('当前来源受限，停止操作此站，判断是否有其他公开来源。')
            if state == 'loaded' and public_url(view.url().toString()):
                page = snapshot(data)
                step['excerpt'] = page['text'][:380]
                return self.think(page)
            return self.think({})

        if state in MESSAGES:
            return self.pause(view, state)
        if resuming:
            if state != 'loaded' or not data.get('found'):
                return self.say('还未核对到目标内容，保持暂停。')
            self.reset_page()
            from navigation import observe, describe
            return observe(self.w, lambda d: self.say(describe(d) or '页面可用 · ' + view.title()[:90]))
        if self.held:
            if self.held != 'denied' and view.xy_origin == origin(view.url()):
                return self.display(self.held)
            self.reset_page()
        self.dispatch(view.xy_ok)

    def dispatch(self, ok):
        self.w.voice.voice.loaded(ok)
        self.w.assistant.navigated(ok)


