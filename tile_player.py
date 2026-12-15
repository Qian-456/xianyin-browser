"""Control the active public game through its normal arrow keys."""
import re
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication
BOARD=r"""(()=>{
 if(!/^(www\.)?2048\.org$/.test(location.hostname)||location.pathname!=='/')return null;
 if(document.querySelectorAll('.game-container .grid-cell').length!==16)return null;
 const a=Array(16).fill(0);
 for(const e of document.querySelectorAll('.tile-container > .tile')){
  const m=e.className.match(/tile-position-([1-4])-([1-4])/);
  if(!m||!e.offsetWidth)continue;
  const i=(m[2]-1)*4+Number(m[1])-1;
  a[i]=Math.max(a[i],Number(e.innerText.trim())||0);
 }
 if(!a.some(Boolean))return null;
 return {a,over:!!document.querySelector('.game-message.game-over,.game-message.game-won'),
 editing:!!document.activeElement?.matches('input,textarea,select,[contenteditable=true]')};
})()"""
KEYS={'左':Qt.Key_Left,'右':Qt.Key_Right,'上':Qt.Key_Up,'下':Qt.Key_Down}
def best(a):
    # Score actual movable lines. Favor adjacent pairs and keep large tiles in a corner.
    votes={}
    for key,step,base,stride in [('左',1,0,4),('下',-4,12,1),('右',-1,3,4),('上',4,0,1)]:
        moves=False;points={'左':4,'下':5,'右':0,'上':-6}[key]
        for i in range(4):
            line=[a[base+i*stride+j*step] for j in range(4)]
            vals=[x for x in line if x]
            if vals!=line[:len(vals)]:moves=True
            for x,y in zip(vals,vals[1:]):
                if x==y:moves=True;points+=4+x.bit_length()
            if line[0]==max(a) and line[0]:points+=3
        if moves:votes[key]=points
    return max(votes,key=votes.get) if votes else None

class Player:
    def __init__(self,w):
        self.w=w;self.active=False;self.epoch=0;self.pending=False
    def here(self):
        u=self.w.web.url()
        return u.scheme()=='https' and u.host() in ('2048.org','www.2048.org') and u.path()=='/' and u.port(-1) in (-1,443)
    def stop(self,reason='已暂停'):
        if self.pending:self.pending=False;self.epoch+=1;self.w.assistant.game_stop.hide()
        if not self.active:return
        self.active=False;self.epoch+=1
        self.w.assistant.game_stop.hide()
        self.w.assistant.say(f'{reason}。已验证 {self.n} 步。',speak=False)
    def start(self,count=100):
        self.w.assistant.manual.cancel()
        self.stop()
        if not self.here():return '请先打开 2048.org。'
        self.active=True;self.epoch+=1;self.n=0;self.before=None;self.count=count
        self.view=self.w.web;self.gen=self.w.gen;self.tries=0
        self.w.assistant.game_stop.show()
        self.view.setFocus()
        self.schedule(5)
        return '已开始操作 2048，按 Esc 可随时暂停。'
    def schedule(self,ms):
        epoch=self.epoch
        def step():
            if not self.active or self.epoch!=epoch:return
            if not self.current():return self.stop()
            self.w.js(BOARD,lambda d:self.act(d) if self.active and epoch==self.epoch else None)
        QTimer.singleShot(ms,step)
    def current(self):
        return self.here() and self.w.web is self.view and self.gen==self.w.gen and self.view.isVisible() and not self.w.isMinimized() and not QApplication.activeModalWidget() and (QApplication.platformName()=='offscreen' or self.w.isActiveWindow())
    def act(self,d):
        if not self.current():return self.stop()
        if not d or (self.before is not None and self.before==d['a']):
            self.tries+=1
            if self.tries> (5 if d else 32):return self.stop('未检测到棋盘变化')
            return self.schedule(160)
        self.tries=0
        if d['editing']:return self.stop('正在编辑网页')
        a=d['a']
        if self.before is not None:
            self.n+=1

        if d['over'] or self.n>=self.count:return self.stop('本轮结束，最大数字为 '+str(max(a)))
        name=best(a)
        if not name:return self.stop('没有可行方向')
        self.before=a
        obj=self.view.focusProxy() or self.view
        for t in [QKeyEvent.KeyPress,QKeyEvent.KeyRelease]:
            QApplication.sendEvent(obj,QKeyEvent(t,KEYS[name],Qt.NoModifier))
        self.schedule(310)
    def command(self,t):
        t=re.sub(r'[\s，。！!、]','',t)
        if t == '继续': return None  # 单独的“继续”留给任务复查
        t=t.replace('二零四八','2048').replace('两千零四十八','2048')
        m=re.fullmatch(r'(?:请|能不能|帮忙|帮我|给我|你|来|开始|继续|自动|主动|接着|代|试玩|打开|并|一下|操作|玩|玩儿|打|进行|网页|网站|一把|再|先|这个|一轮|下|的|然后|并且|自己|来个|托管|运行|游戏|一局|吧|2048)+?(?:(\d{1,3})步)?',t)
        if m and ('2048' in t or self.here()) and any(s in t for s in ('玩','托管','打2048','操作','继续','运行')):
            self.stop()
            count=max(1,min(int(m[1] or 100),300))
            if not self.here():
                from PySide6.QtCore import QUrl
                self.w.web.setUrl(QUrl('https://www.2048.org/'))
                self.pending=True;self.w.assistant.game_stop.show();self.epoch+=1;ep=self.epoch;view=self.w.web
                def ready(attempt=0):
                    if ep!=self.epoch:return
                    if self.w.web is not view:return self.stop()
                    if self.here() and (not view.page().isLoading() or attempt>=12):self.start(count);return
                    if attempt>=70:self.stop();return self.w.assistant.say('网页未准备好，已停止。',speak=False)
                    QTimer.singleShot(240,lambda:ready(attempt+1))
                QTimer.singleShot(240,ready)
                return '正在打开 2048，加载后开始。'
            return self.start(count)
        return ''

