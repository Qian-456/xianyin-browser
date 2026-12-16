import sys, os, json, re, time, hashlib, traceback
os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS','--disable-gpu')
os.environ.setdefault('QT_QUICK_BACKEND','software')
from pathlib import Path
from PySide6.QtCore import Qt, QUrl, QTimer, QThread, Signal, Slot, QObject, QStandardPaths
from PySide6.QtGui import QKeySequence, QShortcut, QColor
from PySide6.QtWidgets import (QTabWidget,QListWidget,QApplication,QMainWindow,QWidget,QHBoxLayout,QVBoxLayout,QPushButton,
    QLineEdit,QCheckBox,QLabel,QSplitter,QTableWidget,QTableWidgetItem,QHeaderView,QComboBox,QAbstractItemView)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineSettings
ROOT=Path(__file__).resolve().parent
DEMO=QUrl.fromLocalFile(str(ROOT/'demo.html'))
SCRIPT=(ROOT/'field.js').read_text(encoding='utf-8-sig')
PAY=re.compile(r'(?:面议|\d{1,7}(?:\.\d+)?(?:[-~至]\d{1,7}(?:\.\d+)?)?(?:[Kk万](?:[·•]?\d{1,2}薪)?|元/(?:天|日|月|小时)|元))')
def valid(text,mode):
    if not text or re.search(r'[\uE000-\uF8FF\uFFFD]',text):return False
    if mode==2:return True
    if mode==1:return bool(re.fullmatch(r'[-+¥￥]?\d[\d,]*(?:\.\d+)?%?',text))
    m=re.match(r'([\d.]+)[-~至]([\d.]+)',text)
    return bool(PAY.fullmatch(text)) and (not m or float(m[1])<=float(m[2]))
def site(url):
    if url==DEMO:return 'local-demo'
    if url.scheme() not in ('http','https'):return ''
    clean=QUrl();clean.setScheme(url.scheme());clean.setHost(url.host());clean.setPort(url.port());clean.setPath(url.path())
    return clean.toString()

class Worker(QObject):
    done=Signal(object)
    model=None
    @Slot(object)
    def run(self,job):
        try:
            import numpy as np,cv2
            if self.model is None:
                from rapidocr_onnxruntime import RapidOCR
                self.model=RapidOCR(intra_op_num_threads=3,inter_op_num_threads=1)
            for row in job['rows']:
                if not row.get('im'):continue
                im=row.pop('im')
                a=np.frombuffer(im.constBits(),np.uint8).reshape(im.height(),im.bytesPerLine())[:,:im.width()*4].reshape(im.height(),im.width(),4)[:,:,:3].copy()
                g=cv2.cvtColor(a,cv2.COLOR_BGR2GRAY)
                edge=np.median(np.r_[g[0],g[-1],g[:,0],g[:,-1]])
                mask=np.abs(g.astype(float)-edge)>40
                yy,xx=np.where(mask)
                if len(yy)<6:continue
                c=a[yy.min():yy.max()+1,xx.min():xx.max()+1]
                if edge<100:c=255-c
                if c.shape[0]<5:continue
                c=cv2.resize(c,None,fx=44/c.shape[0],fy=44/c.shape[0],interpolation=cv2.INTER_CUBIC)
                c=cv2.copyMakeBorder(c,6,6,9,9,cv2.BORDER_REPLICATE)
                results,_=self.model(c,use_det=False,use_cls=False)
                if results:
                    raw,score=results[0]
                    val=re.sub(r'\s+','',raw).replace('–','-').replace('—','-')
                    row.update(value=val,source='OCR',score=round(float(score),3),ok=score>=.95 and valid(val,job['mode']))
        except Exception as e:
            job['error']=str(e)[:120]
        self.done.emit(job)

class Browser(QMainWindow):
    work=Signal(object)
    def __init__(self,testing=False):
        super().__init__()
        self.testing=testing
        self.setWindowTitle('弦音  ·  浏览器助手')
        self.resize(1340,880)
        self.setMinimumSize(950,620)
        root=QWidget();self.setCentralWidget(root)
        allbox=QVBoxLayout(root);allbox.setContentsMargins(0,0,0,0);allbox.setSpacing(0)
        from browser_tabs import Pages,HOME
        self.pages=Pages(self,allbox,DEMO)
        def button(layout,txt,fn,style=''):
            b=QPushButton(txt);b.setObjectName(style);b.clicked.connect(fn);layout.addWidget(b);return b
        from replanner import Replanner
        self.replan=Replanner(self,allbox)
        split=QSplitter();allbox.addWidget(split,1);split.addWidget(self.pages.stack)
        side=QWidget();side.setMinimumWidth(360);split.addWidget(side);split.setSizes([925,415])
        tabs=QTabWidget()
        outer=QVBoxLayout(side);outer.setContentsMargins(0,0,0,0);outer.addWidget(tabs)
        tools=QWidget();self.history=QListWidget();self.history.setWordWrap(True)
        tabs.addTab(tools,'当前任务');tabs.addTab(self.history,'本次记录')
        def toggle_panel():self.assistant.toggle()
        split.setChildrenCollapsible(False)
        self.panelKey=QShortcut(QKeySequence('Alt+Shift+N'),self)
        self.panelKey.activated.connect(toggle_panel)
        panel=QVBoxLayout(tools);panel.setContentsMargins(20,22,20,16);panel.setSpacing(9)
        def label(t,style=''):
            q=QLabel(t);q.setTextFormat(Qt.PlainText);q.setWordWrap(True);q.setObjectName(style);panel.addWidget(q);return q
        label('任务助手','head')
        label('本地 OCR   /   网页只读   /   逐次确认','mute')
        from call_panel import Calls
        self.voice=Calls(self);panel.addWidget(self.voice)
        self.state=label('尚未记录位置','info')
        line=QHBoxLayout();panel.addLayout(line);line.addWidget(QLabel('字段类型'))
        self.mode=QComboBox();self.mode.addItems(['薪资','数字 / 金额','单行文本']);line.addWidget(self.mode,1)
        actions=QHBoxLayout();panel.addLayout(actions)
        self.pick=button(actions,'选取字段',self.start_pick)
        self.read=button(actions,'读取本页',self.scan,'go')
        self.watch=QCheckBox('本页自动更新 · 仅窗口在前台时')
        panel.addWidget(self.watch)
        self.live=QTimer(self);self.live.setInterval(1500);self.live.timeout.connect(self.auto_read)
        self.watch.toggled.connect(lambda on:self.live.start() if on else self.live.stop())
        self.note=label('点击选取字段，再点网页上的一个日薪。','mute')
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(['记录','当前值','来源'])
        self.table.verticalHeader().hide();self.table.setWordWrap(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        self.table.setColumnWidth(1,129);self.table.setColumnWidth(2,74)
        panel.addWidget(self.table,1)
        self.stats=label('未读取','info')
        button(panel,'复制已确认格式的结果',self.copy)
        button(panel,'忘记此页字段',self.forget)
        label('字段规则保存在本机。生成报告会保存本地网页。','mute')
        self.setStyleSheet((ROOT/'theme.qss').read_text(encoding='utf-8-sig'))
        self.thread=QThread();self.worker=Worker();self.worker.moveToThread(self.thread)
        self.work.connect(self.worker.run);self.worker.done.connect(self.finish);self.thread.start()
        self.timer=QTimer(self);self.timer.setInterval(160);self.timer.timeout.connect(self.poll)
        self.file=Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))/'rules.json'
        try:self.rules={} if testing else json.loads(self.file.read_text(encoding='utf8'))
        except (OSError,ValueError):self.rules={}
        self.gen=0;self.cache={};self.rows=[];self.busy=False
        self.mode.currentIndexChanged.connect(self.reset)
        self.esc=QShortcut(QKeySequence('Escape'),self);self.esc.activated.connect(self.cancel);self.esc.activated.connect(self.replan.cancel);self.esc.activated.connect(lambda:self.assistant.interrupt())
        from companion import Assistant
        self.assistant=Assistant(self,side,tabs,outer,DEMO)
        self.web.setUrl(DEMO if testing or type(self).__name__=='Demo' or '--demo' in sys.argv else HOME)
    def auto_read(self):
        if self.isActiveWindow() and not self.busy and not self.timer.isActive() and self.key() in self.rules:
            self.scan()
    def key(self):
        return str(self.mode.currentIndex())+'|'+site(self.web.url())
    def changed(self,url):
        self.addr.setText('本地体验' if url==DEMO else url.toDisplayString());self.reset()
    def reset(self,*_):
        import page_guide
        page_guide.cancel(self)
        self.cancel();self.watch.setChecked(False);self.gen+=1;self.timer.stop();self.cache.clear();self.rows=[];self.table.setRowCount(0)
        self.stats.setText('未读取');self.busy=False
        self.pick.setText('选取字段');self.read.setEnabled(True);self.pick.setEnabled(True)
        self.state.setText('已记住位置 · 可直接读取' if self.key() in self.rules else '首次使用 · 请选取一处示例')
        self.note.setText('记录相同结构的可见字段，按 Esc 可取消。')
    def loaded(self,ok):
        if not ok:self.note.setText('网页未加载成功，请检查地址或网络。')
        if ok and self.testing and self.web.url()==DEMO:QTimer.singleShot(550,self.test_pick)
    def save(self):
        if self.testing:return
        self.file.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.file.with_suffix('.tmp');tmp.write_text(json.dumps(self.rules,ensure_ascii=False),encoding='utf8');tmp.replace(self.file)
    def forget(self):
        self.cancel();self.rules.pop(self.key(),None);self.save();self.reset()
    def js(self,expr,cb=lambda _:None):
        token=self.gen
        self.web.page().runJavaScript("JSON.stringify(("+expr+") ?? null)",1,lambda x:cb(json.loads(x) if x else None) if self.gen==token else None)
    def script(self,cmd,cb=lambda _:None):self.js(SCRIPT+'('+json.dumps(cmd)+')',cb)
    def cancel(self):
        if self.timer.isActive():
            self.timer.stop();self.gen+=1;self.script({'stop':True});self.pick.setText('选取字段')
            self.read.setEnabled(True);self.note.setText('已取消选取')
    def start_pick(self):
        if self.replan.held:return self.replan.display(self.replan.held)
        if self.timer.isActive():return self.cancel()
        if not site(self.web.url()):return
        self.gen+=1;self.read.setEnabled(False);self.pick.setText('取消选取')
        self.note.setText('请点一处完整的字段值。避免点击按钮、链接或敏感信息。')
        self.script({'pick':True});self.timer.start()
    def poll(self):
        self.js('window.selected || null',self.selected)
    def selected(self,d):
        if not d or not self.timer.isActive():return
        self.cancel()
        if 'error' in d:self.note.setText(d['error']);return
        token=self.gen
        QTimer.singleShot(180,lambda:self.scan(rule={'sel':d['sel']}) if token==self.gen else None)
    def scan(self,*_,rule=None):
        if self.replan.held:return self.replan.display(self.replan.held)
        if self.busy:return
        saved=self.rules.get(self.key())
        if not rule and not saved:return self.start_pick()
        self.busy=True;self.gen+=1;self.pick.setEnabled(False);self.read.setEnabled(False)
        if not self.watch.isChecked():self.note.setText('正在定位当前视口的字段…')
        self.rows=[]
        job=dict(start=time.perf_counter(),gen=self.gen,rule=rule or saved,mode=self.mode.currentIndex(),new=bool(rule))
        self.script(job['rule'],lambda items:self.collect(items,job))
    def collect(self,items,job):
        job['rows']=[]
        if not items:
            job['error']='未找到完整可见的字段，请滚动或重新选取。';return self.finish(job)
        snap=None
        for item in items:
            raw=item['text']
            if job['mode']!=2:raw=re.sub(r'\s+','',raw)
            row=dict(label=item['label'] or '第 %d 行'%(len(job['rows'])+1),source='文本',value=raw,ok=True)
            job['rows'].append(row)
            if valid(raw,job['mode']):continue
            if snap is None:snap=self.web.grab().toImage()
            x,y,w,h=item['rect'];W,H=snap.width(),snap.height()
            im=snap.copy(round(x*W),round(y*H),max(1,round(w*W)),max(1,round(h*H))).convertToFormat(snap.Format.Format_RGB32)
            key=(im.width(),im.height(),hashlib.sha256(im.constBits()).digest())
            if key in self.cache:row.update(value=self.cache[key],source='缓存',key=key);continue
            row.update(value='',im=im,key=key,ok=False,source='待核对')
        job['sig']=items
        if any('im' in r for r in job['rows']):
            self.note.setText('正在本机识别局部图像，首次运行需要加载模型…')
            self.work.emit(job)
        else:self.finish(job)
    @Slot(object)
    def finish(self,job):
        if self.gen!=job['gen']:return
        if 'error' in job:return self.show_rows(job)
        self.script(job['rule'],lambda items:self.verify(items,job))
    def verify(self,items,job):
        if items!=job['sig']:job['error']='页面已变化，请重新读取。'
        elif any('key' in row for row in job['rows']):
            snap=self.web.grab().toImage()
            for row,item in zip(job['rows'],items):
                if 'key' not in row:continue
                x,y,w,h=item['rect'];W,H=snap.width(),snap.height()
                im=snap.copy(round(x*W),round(y*H),max(1,round(w*W)),max(1,round(h*H))).convertToFormat(snap.Format.Format_RGB32)
                if hashlib.sha256(im.constBits()).digest()!=row['key'][2]:
                    job['error']='识别时数字有变化，请重新读取。';break
        self.show_rows(job)
    def show_rows(self,job):
        self.busy=False;self.pick.setEnabled(True);self.read.setEnabled(True)
        if 'error' in job:
            self.table.setRowCount(0);self.watch.setChecked(False);self.note.setText(job['error']);self.stats.setText('本次未写入')
            if self.testing:print(job['error'],flush=True);QApplication.exit(3)
            return
        rows=self.rows=job['rows'];self.table.setRowCount(len(rows))
        if len(self.cache)>180:self.cache.clear()
        for n,r in enumerate(rows):
            if 'key' in r and r['ok']:self.cache[r['key']]=r['value']
            for j,s in enumerate([r['label'],r['value'] or '—',r['source'] if r['ok'] else '待核对']):
                t=QTableWidgetItem(s);t.setToolTip(s+('  '+str(r['score']) if j==2 and 'score' in r else ''))
                if not r['ok']:t.setForeground(QColor('#bf5427'))
                self.table.setItem(n,j,t)
            self.table.setRowHeight(n,42)
        if any(r['ok'] for r in rows) and self.rules.get(self.key())!=job['rule']:
            self.rules[self.key()]=job['rule'];self.save();self.state.setText('已记住位置 · 按当前页面结构定位')
        if not any(r['ok'] for r in rows):
            self.watch.setChecked(False);self.state.setText('没有可靠结果 · 请重新选取');self.note.setText('本次未保存新规则，检查字段类型或选取范围。')
        else:self.note.setText('表格是本地草稿。复制前请核对数值和单位。')
        counts=[sum(r['source']==s for r in rows) for s in ['文本','OCR','缓存']]
        duration=round((time.perf_counter()-job['start'])*1000)
        self.history.insertItem(0,time.strftime('%H:%M:%S')+'    '+self.mode.currentText()+'  ·  '+str(len(rows))+' 行    '+str(duration)+' ms  /  OCR '+str(counts[1])+'  缓存 '+str(counts[2]))
        if self.history.count()>50:self.history.takeItem(50)
        self.stats.setText('文本 %d   ·   OCR %d   ·   缓存 %d   /   %d ms'%(*counts,duration))
        if self.testing:
            print(json.dumps([[(r['label'],r['value'],r['source'],r['ok'],r.get('score')) for r in rows],duration],ensure_ascii=False),flush=True)
            self.check(rows,counts)
    def copy(self):
        if self.busy:return
        def safe(x):
            x=' '.join(x.split())
            return "'"+x if x.startswith(('=','+','-','@')) else x
        lines=[safe(r['label'])+'\t'+safe(r['value']) for r in self.rows if r['ok']]
        if lines:
            QApplication.clipboard().setText('\n'.join(lines));self.note.setText('已复制 %d 行，可粘贴到表格。'%len(lines))
        else:self.note.setText('暂无可复制的结果')
    def test_pick(self):
        self.step=0;self.start_pick()
        self.js("(()=>{let r=document.querySelector('.pay').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()",self.click_demo)
    def click_demo(self,xy):
        from PySide6.QtTest import QTest
        from PySide6.QtCore import QPoint
        obj=self.web.focusProxy() or self.web
        QTest.mouseClick(obj,Qt.LeftButton,Qt.NoModifier,QPoint(int(xy[0]),int(xy[1])))
    def check(self,rows,counts):
        if self.step==0:
            self.first=[r['value'] for r in rows];self.step=1;QTimer.singleShot(230,self.scan)
        elif self.step==1:
            self.hit=counts[2];self.step=2
            self.js("document.querySelector('button').click()",lambda _:QTimer.singleShot(450,self.scan))
        elif self.step==2:
            self.changed_ok=counts==[1,1,2] and rows[0]['value']=='320-480元/天'
            self.step=3;self.cache.clear()
            self.js("document.querySelector('main').style.marginTop='55px'",lambda _:QTimer.singleShot(350,self.scan))
        else:
            success=(self.first==['270-450元/天','350-450元/天','面议','200-300元/天'] and self.hit==3 and rows[0]['value']=='320-480元/天' and counts==[1,3,0] and self.changed_ok and all(r['ok'] for r in rows))
            QApplication.exit(0 if success else 4)
    def shutdown(self):
        self.assistant.desktop.shutdown()
        self.voice.stop()
        self.gen+=1;self.thread.quit();self.thread.wait()
if __name__=='__main__':
    app=QApplication(sys.argv[:1]);app.setApplicationName('BrowserAssistantOrb')
    testing='--test' in sys.argv
    win=Browser(testing);win.show()
    if testing:QTimer.singleShot(23000,lambda:app.exit(8))
    app.aboutToQuit.connect(win.shutdown)
    sys.exit(app.exec())


