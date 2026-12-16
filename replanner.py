"""弦音网页任务。模型按网页证据决定下一步，验证和登录由用户处理。"""
import time

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLabel

from PySide6.QtNetwork import QNetworkAccessManager
from public_queries import public_url, EXTRACT, snapshot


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
    if (/please solve (?:the |this )?challenge(?: below)? to continue|complete (?:the |this )?(?:security )?challenge to continue|请完成下方验证以继续/.test(t)
            || any('iframe[src*="captcha" i],iframe[title*="challenge" i],input[name*="captcha" i]'))
        return {state:'challenge'};
    if (/performing security verification|security check required|verify (?:that )?you(?:.re| are) (?:a )?(?:human|not a robot)|unusual traffic|just a moment\.{3}|请完成.{0,8}验证|人机验证|安全验证|验证码验证|滑动验证|正在验证您/.test(t))
        return {state:'challenge'};
    if (any('input[type=password],input[autocomplete=one-time-code]') || /^(sign in|log in|登录|请登录)(\s*[-|]|$)/i.test(document.title.trim()))
        return {state:'login'};
    if (!body) return {state:'empty'};
    /*CHECK*/
    return {found:body.length>40 && any('main,article,h1,[role=main],a[href]')};
})()"""


# No page data is returned while the challenge is active.
READABLE=PROBE.replace('/*CHECK*/',r"""
    if (any('iframe[src*="captcha" i],iframe[title*="challenge" i],input[name*="captcha" i]'))
        return {state:'challenge'};
    return {found:body.trim().length>40 && any('main,article,h1,h2,[role=main]')};
""")
READ_HEADINGS=r"""(()=>{
    const select=s=>Array.from(document.querySelectorAll(s))
        .filter(el=>el.getClientRects().length && el.checkVisibility({checkVisibilityCSS:true}))
        .map(el=>el.innerText?.trim().replace(/\s+/g,' ').slice(0,100)).filter(Boolean);
    const headings=select('main h1,main h2,article h1,article h2,h2 a,[role=heading]');
    return Array.from(new Set(headings.length?headings:select('h1,h2,main p,article p'))).slice(0,4);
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
        self.review_view=None
        self.review_urls=set()
        self.review_hits=0
        self.review_timer=QTimer(w)
        self.notice_turn=self.notice_call=None
        self.review_timer.setInterval(1250)
        self.review_timer.timeout.connect(self.review)
        self.plan = None
        self.net = None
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
        hint=' 完成后将自动复查，不重放操作。' if state=='challenge' and self.review_view is self.w.web else ' 助手已暂停，不会重放之前的操作。'
        self.label.setText(MESSAGES[state] + hint)
        self.check.setVisible(state != 'denied')
        self.banner.show()

    def stop_review(self):
        if self.notice_call:
            self.w.voice.q.verification_notice(self.notice_turn,self.notice_call,passed=False)
        self.notice_turn=self.notice_call=None
        self.review_timer.stop()
        self.review_view=None
        self.review_hits=0

    def review_ready(self):
        view=self.review_view
        return (view is not None and view is self.w.web and self.held=='challenge'
                and not self.plan and time.monotonic()<view.xy_until
                and view.url().toString().split('#')[0] in self.review_urls)

    def review(self):
        view=self.review_view
        if not self.review_ready():
            self.stop_review()
            return
        if view.page().isLoading() or not view.xy_ok:
            self.review_hits=0
            return
        ticket=self.ticket
        def got(data):
            if (self.review_view is not view or ticket!=self.ticket or not self.review_ready()
                    or view.page().isLoading()):
                return
            state=classify(getattr(view,'xy_http',0),view.xy_ok,data or {})
            if state!='loaded' or not (data or {}).get('found'):
                self.review_hits=0
                return
            self.review_hits+=1
            if self.review_hits>=2:
                self.verified(view)
        self.w.js(READABLE,got)

    def verified(self,view):
        # Clear the one-shot guard before notification. Never replay a pending action.
        self.ticket+=1
        ticket=self.ticket
        gen=self.w.gen
        q=self.w.voice.q
        turn,cid=self.notice_turn,self.notice_call
        self.notice_call=None
        self.reset_page()
        self.w.statusBar().showMessage('验证通过，开始读取。',8000)
        self.w.assistant.play_cue('ding')
        done=False
        def read(rows):
            nonlocal done
            if done:return
            done=True
            if ticket!=self.ticket or self.w.gen!=gen or view is not self.w.web or self.held or rows is None:
                if cid:q.verification_notice(turn,cid,passed=False)
                return
            if turn:
                share=self.w.assistant.share_verified.isChecked()
                q.verification_notice(turn,cid,count=len(rows),headings=rows if share else None)
            if rows:
                self.say('本页内容\n'+'\n'.join(rows))
            else:
                self.say('未提取到可读内容。')
        self.w.js(READ_HEADINGS,read)
        QTimer.singleShot(3000,lambda:read(None))

    def reset_page(self):
        self.stop_review()
        self.w.web.xy_hold = False
        self.banner.hide()

    def run_experiment(self, goal):
        # 仅供单独的测试脚本使用。普通对话不读取规划密钥。
        import planning_model
        w = self.w
        if not planning_model.api_key(w.voice.key):
            return self.say('实验缺少百炼配置。')
        if self.net is None:
            self.net = QNetworkAccessManager(w)
        w.pages.add(start=False, research=True)
        self.plan = goal
        self.steps = []
        self.blocked = set()
        self.timeout.start(150000)
        self.say('开始公开调研 · ' + goal)
        self.think({})

    # 模型只提议打开公开网址、作答或停止。模型回调过期时丢弃。
    def think(self, page, retry=True):
        import planning_model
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
        self.plan = None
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
        self.stop_review()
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
        if state=='challenge' and self.review_view is view and self.review_ready():
            return
        status = 'blocked' if state == 'denied' else 'waiting_for_user'
        self.stop_review()
        if state=='challenge' and not self.plan:
            q=self.w.voice.q
            if q.active:self.notice_turn=q.notice_turn
            self.review_view=view
            self.review_urls={view.url().toString().split('#')[0]}
            requested=view.page().requestedUrl()
            if requested.scheme()=='https' and not requested.userInfo():
                self.review_urls.add(requested.toString().split('#')[0])
            self.review_timer.start()
            self.display(state)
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
        script = READABLE if resuming and self.held=='challenge' else PROBE.replace('/*CHECK*/', EXTRACT if goal else '')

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
            if self.held=='challenge':
                return self.verified(view)
            self.reset_page()
            from navigation import observe, describe
            return observe(self.w, lambda d: self.say(describe(d) or '页面可用 · ' + view.title()[:90]))
        if self.held:
            if self.review_ready():
                self.review_hits=0
                return self.display(self.held)
            self.stop_review()
            if self.held != 'denied' and view.xy_origin == origin(view.url()):
                return self.display(self.held)
            self.reset_page()
        self.dispatch(view.xy_ok)

    def dispatch(self, ok):
        self.w.voice.voice.loaded(ok)
        self.w.assistant.navigated(ok)


