import json,re
from pathlib import Path
from PySide6.QtWidgets import QWidget,QTabBar,QStackedWidget,QHBoxLayout,QPushButton,QLineEdit,QMenu,QFileDialog,QMessageBox
from PySide6.QtCore import Qt,QUrl,QSettings,QMarginsF,QTimer
from PySide6.QtGui import QShortcut,QKeySequence,QPageSize,QPageLayout
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineSettings
from web_actions import target
import browser_handoff as handoff
HOME=QUrl.fromLocalFile(str(Path(__file__).with_name('home.html').resolve()))

class Pages:
    def __init__(self,w,box,demo):
        self.w=w;self.demo=demo;self.closed=[];self.keys=[]
        self.settings=QSettings('BrowserAssistantDemo','WebTest' if w.testing else 'Web')
        self.stack=QStackedWidget();self.strip=QTabBar();t=self.strip
        t.setObjectName('strip');t.setExpanding(False);t.setTabsClosable(True);t.setElideMode(Qt.ElideRight)
        t.setUsesScrollButtons(True)
        t.tabCloseRequested.connect(self.close);t.currentChanged.connect(self.switch)
        def row(name):
            widget=QWidget();widget.setObjectName(name);box.addWidget(widget)
            h=QHBoxLayout(widget);h.setContentsMargins(12,5,12,5);h.setSpacing(5);return h
        def btn(h,s,fn,tip):
            b=QPushButton(s);b.setCursor(Qt.PointingHandCursor);b.setToolTip(tip);b.setAccessibleName(tip);b.clicked.connect(lambda:fn());h.addWidget(b);return b
        h=row('tabrow');h.addWidget(t)
        btn(h,'＋',self.add,'新建标签页  Ctrl+T');h.addStretch(1)
        def lookup():
            from xy_finder import open_finder
            open_finder(w)
        self.lookup=btn(h,'查找操作',lookup,'查找本地操作  Ctrl+Shift+K')
        btn(h,'弦音  ✧',lambda:w.assistant.toggle(),'切换 AI 助手  Alt+Shift+N').setObjectName('ask')
        h=row('bar')
        self.back=btn(h,'←',lambda:w.web.back(),'后退  Alt+←')
        self.forward=btn(h,'→',lambda:w.web.forward(),'前进  Alt+→')
        btn(h,'↻',lambda:w.web.reload(),'刷新  Ctrl+R')
        btn(h,'⌂',lambda:w.web.setUrl(HOME),'主页')
        w.addr=QLineEdit();w.addr.setPlaceholderText('搜索或输入网址');w.addr.setClearButtonEnabled(True)
        w.addr.returnPressed.connect(self.navigate);h.addWidget(w.addr,1)
        self.external=btn(h,'用 Chrome 打开',lambda:self.external_open('Chrome'),'在日常 Chrome 窗口中打开当前地址，保留原标签页')
        self.external.hide()
        self.star=btn(h,'☆',self.mark,'收藏或取消收藏  Ctrl+D')
        self.more=btn(h,'⋯',self.menu,'书签与更多操作')
        for key,fn in [('Ctrl+Shift+K',lookup),('Ctrl+T',self.add),('Ctrl+W',lambda:self.close(t.currentIndex())),('Ctrl+Shift+T',self.restore),
              ('Ctrl+L',self.focus),('Ctrl+D',self.mark),('Ctrl+R',lambda:w.web.reload()),('Alt+Left',lambda:w.web.back()),
              ('Alt+Right',lambda:w.web.forward()),('Ctrl+Tab',lambda:t.setCurrentIndex((t.currentIndex()+1)%t.count()))]:
            k=QShortcut(QKeySequence(key),w);k.activated.connect(fn);self.keys.append(k)
        self.add(None,False)
    def focus(self):
        self.w.addr.setFocus();self.w.addr.selectAll()
    def add(self,url=None,start=True,research=False):
        v=QWebEngineView()
        if research:
            from public_queries import ResearchPage
            from PySide6.QtWebEngineCore import QWebEngineProfile
            profile = QWebEngineProfile(self.w)
            page = ResearchPage(profile, v)
            v.setPage(page)
            page.destroyed.connect(profile.deleteLater)
        for flag in [QWebEngineSettings.JavascriptCanOpenWindows,QWebEngineSettings.LocalContentCanAccessRemoteUrls]:
            v.settings().setAttribute(flag,False)
        v.setMinimumSize(180,100);self.stack.addWidget(v)
        v.titleChanged.connect(lambda s:self.title(v,s))
        v.iconChanged.connect(lambda icon:self.strip.setTabIcon(self.stack.indexOf(v),icon))
        v.urlChanged.connect(lambda u:self.changed(v,u))
        v.loadStarted.connect(lambda:self.external.hide() if v is self.w.web else None)
        v.loadStarted.connect(lambda:self.w.reset() if v is self.w.web else None)
        v.loadStarted.connect(lambda:setattr(v,'xy_http',0))
        v.page().loadingChanged.connect(lambda info:setattr(v,'xy_http',info.errorCode()) if info.errorCode()>=100 else None)
        v.loadFinished.connect(lambda ok:self.loaded(v,ok))
        v.page().newWindowRequested.connect(lambda req:self.popup(v,req))
        i=self.strip.addTab('新标签页');self.strip.setCurrentIndex(i)
        if start:
            v.setUrl(url or HOME)
            if not url:self.focus()
        return v
    def popup(self,v,req):
        if v is self.w.web and req.isUserInitiated() and req.requestedUrl().scheme() in ('http','https'):
            self.add(req.requestedUrl())
    def title(self,v,s):
        i=self.stack.indexOf(v)
        if i>=0:self.strip.setTabText(i,(s or '新标签页').replace('&','&&'));self.strip.setTabToolTip(i,s)
    def switch(self,i):
        if i<0:return
        w=self.w
        if hasattr(w,'assistant'):
            w.replan.cancel()
        import page_guide
        page_guide.cancel(w)
        self.stack.setCurrentIndex(i)
        w.web=self.stack.widget(i)
        if hasattr(w,'assistant'):
            if w.replan.held:w.replan.display(w.replan.held)
            if w.voice.voice.request:w.voice.voice.reply('expired')
            self.changed(w.web,w.web.url())
    def loaded(self,v,ok):
        if v is not self.w.web:return
        handoff.check(self,v,ok)
        self.update();self.w.loaded(ok);self.w.replan.loaded(v,ok)
    def changed(self,v,u):
        if v is not self.w.web:return
        self.external.hide()
        self.w.changed(u)
        if u==HOME:self.w.addr.clear()
        self.update()
    def update(self):
        v=self.w.web
        self.back.setEnabled(v.history().canGoBack());self.forward.setEnabled(v.history().canGoForward())
        self.star.setText('★' if v.url().toString() in self.marks() else '☆')
    def close(self,i):
        if i<0:return
        v=self.stack.widget(i)
        if v.url().scheme() in ('https','http') or v.url()==self.demo:self.closed=(self.closed+[v.url()])[-20:]
        if self.strip.count()==1:self.add()
        self.strip.blockSignals(True)
        self.strip.removeTab(i);self.stack.removeWidget(v);v.deleteLater()
        self.strip.blockSignals(False);self.switch(self.strip.currentIndex())
    def restore(self):
        if self.closed:self.add(self.closed.pop());return True
        return False
    def navigate(self):
        t=self.w.addr.text().strip()
        if not t:return
        url=target(t,self.demo)
        if not url and t.startswith('http://'):
            u=QUrl(t)
            if u.isValid() and u.host() and not u.userInfo():url=u
        if not url and '://' not in t:url=target('搜索 '+t,self.demo)
        if url:self.w.replan.cancel();self.w.web.setUrl(url);self.w.web.setFocus()
        else:self.w.addr.setText('地址无效，请输入网页地址')
    def marks(self):
        return json.loads(self.settings.value('marks','{}'))
    def mark(self):
        v=self.w.web;u=v.url().toString()
        if v.url().scheme() not in ('http','https') and v.url()!=self.demo:return '请先打开网页。'
        d=self.marks()
        if u in d:del d[u];s='已取消收藏。'
        else:d[u]=v.title()[:80] or v.url().host();s='已加入书签。'
        self.settings.setValue('marks',json.dumps(d));self.update();return s
    def external_open(self,name):
        self.w.statusBar().showMessage(handoff.handoff(self.w,name),7000)
    def menu(self):
        m=QMenu(self.w)
        for browser in ['Chrome','Edge']:
            action=m.addAction('用 '+browser+' 打开当前页',lambda checked=False,n=browser:self.external_open(n))
            action.setEnabled(handoff.allowed(self.w.web.url()))
        m.addSeparator()
        for name,fn in [('新建标签页    Ctrl+T',self.add),('恢复关闭的标签页    Ctrl+Shift+T',self.restore),('保存网页为 PDF',self.pdf),('职位识别体验',lambda:self.add(self.demo))]:
            m.addAction(name,lambda checked=False,fn=fn:fn())
        m.addSeparator();m.addAction('我的书签').setEnabled(False)
        for u,name in self.marks().items():
            m.addAction(name.replace('&','&&'),lambda checked=False,u=u:self.add(QUrl(u)))
        m.exec(self.more.mapToGlobal(self.more.rect().bottomLeft()));m.deleteLater()
    def pdf(self):
        name=re.sub(r'[\\/:*?"<>|]','_',self.w.web.title())[:75]
        path,_=QFileDialog.getSaveFileName(self.w,'保存网页为 PDF',(name or '网页')+'.pdf','PDF (*.pdf)')
        if path:self.export(path,lambda ok:self.w.statusBar().showMessage('PDF 已保存' if ok else '保存失败',4000))
    def export(self,path,done):
        layout=QPageLayout(QPageSize(QPageSize.A4),QPageLayout.Portrait,QMarginsF(0,0,0,0))
        def save(buf):
            try:
                if not bytes(buf).startswith(b'%PDF'):return done(False)
                Path(path).write_bytes(bytes(buf))
            except OSError:return done(False)
            done(True)
        self.w.web.page().printToPdf(save,layout)
    def command(self,t,reply):
        v=self.w.web
        for browser in ['Chrome','Edge']:
            if re.fullmatch(r'用'+browser+r'打开(?:当前页|本页)?',t.replace(' ',''),re.I):
                reply(handoff.handoff(self.w,browser));return True
        from form_controls import control
        if control(self.w,t,reply):return True
        if t=='重新规划帮助':
            reply('查 NBA 比分 / 查美国电动车价格 / 公开搜索 主题。公开搜索先用百度，必要时改用必应，请勿输入私人信息。指定网站时只访问该站。');return True
        if t in ('网页操作','操作帮助'):
            reply('查看网页控件 / 列出链接 / 打开链接 名称\n页内查找 关键词 / 向下翻页\n列出筛选项 / 筛选 车型=大型车，排序=价格从低到高\n点选候选 Dublin / 点选日期 下月10日\n收藏本页 / 保存为PDF / 恢复标签页');return True
        if t in ('新建标签页','新标签页'):self.add();reply('已打开新标签页。')
        elif t in ('恢复标签页','撤销关闭标签页','恢复关闭的标签页'):reply('已恢复。' if self.restore() else '没有可恢复的标签页。')
        elif t in ('收藏本页','添加书签'):
            reply('已收藏过本页。' if v.url().toString() in self.marks() else self.mark())
        elif t in ('保存网页为PDF','保存为PDF','导出PDF'):self.pdf()
        elif t.startswith('页内查找 ') and t[5:].strip():
            v.page().findText(t[5:].strip(),v.page().FindFlag(0),lambda r:reply('找到 %d 处。'%r.numberOfMatches()))
        elif t in ('向下翻页','向上翻页'):
            self.w.js('window.scrollBy(0,innerHeight*'+('0.8' if '下' in t else '-0.8')+')')
        elif t.startswith('打开链接 ') or t in ('列出链接','查看网页控件','列出候选'):
            import navigation as nav
            if t=='列出链接':
                self.w.js(nav.LINKS,lambda links:reply('\n'.join(dict.fromkeys(n for n,_ in (links or [])[:30])) or '没有可用链接。'))
            elif t.startswith('打开链接 '):
                def go(u):
                    if self.w.assistant.remember.isChecked():
                        self.w.assistant.pending_route=(v.url(),u)
                    self.w.assistant.nav_pending=True
                    self.w.web.setUrl(u)
                nav.follow(self.w,t[5:],go,lambda s:reply({'ambiguous':'有多个同名链接，请指定更完整的名称。','restricted':'此链接可能触发账户操作，请手动核对。'}.get(s,'未找到对应的链接。')))
            else:nav.inspect(self.w,reply)
        else:return False
        return True
