"""Page-scoped manual input. No global keyboard or mouse hooks."""
import re,time
from PySide6.QtCore import Qt,QTimer,QPoint
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

ARROWS=dict(左=Qt.Key_Left,右=Qt.Key_Right,上=Qt.Key_Up,下=Qt.Key_Down)
SENSE="""(()=>{let e=document.activeElement;
 if(!document.body||e?.isContentEditable||e?.matches('input,textarea,select,iframe,[role=textbox],[role=combobox],[role=spinbutton],[role=slider]')||document.querySelector('dialog[open],[aria-modal=true]'))return null;
 return {state:[scrollX,scrollY,e?.id,e?.getAttribute('aria-activedescendant'),document.querySelector('[aria-selected=true]')?.innerText?.slice(0,60)]}
})()"""
XQ="""(()=>{let b=document.querySelector('.cg-wrap.orientation-p1 cg-board'),f=document.querySelector('.analyse__underboard__fen')?.value;
 if(!b||!f)return null;let r=b.getBoundingClientRect();return {fen:f,x:r.x,y:r.y,w:r.width,h:r.height}})()"""
def grid(f):
    return [re.sub('[1-9]',lambda m:'.'*int(m[0]),r) for r in f.split()[0].split('/')]
def locate(f,cmd):
    g=grid(f)
    if len(g)!=10 or any(len(r)!=9 for r in g):return
    red=f.split()[1]=='w'
    name,src,act,dst=cmd
    piece=dict(车='r',马='n',象='b',相='b',士='a',仕='a',将='k',帅='k',炮='c',兵='p',卒='p')[name]
    col=lambda n:9-int(n) if red else int(n)-1
    x=col(src)
    rows=[i for i,r in enumerate(g) if r[x]==(piece.upper() if red else piece)]
    if len(rows)!=1:return
    y=rows[0];step=(-1 if red else 1)*(1 if act=='进' else -1)
    if act=='平':u,v=col(dst),y
    elif piece in 'nba':
        u=col(dst);v=y+step*((3-abs(x-u)) if piece=='n' else abs(x-u))
    else:u,v=x,y+step*int(dst)
    if 0<=u<9 and 0<=v<10 and (x,y)!=(u,v):return x,y,u,v

def parse(text):
    s=re.sub(r'[\s，。！!、,.；;]','',text).lower().replace(chr(20004),chr(20108))
    for phrase,word in [('往左边','左'),('向右边','右'),('朝左边','左'),('往右边','右'),('左箭头','左'),('右箭头','右'),('上箭头','上'),('下箭头','下'),('方向键',''),('接下来','然后'),('接下来再','再'),('两','二')]:s=s.replace(phrase,word)
    s=s.translate(str.maketrans('一二三四五六七八九','123456789'))
    token=re.compile(r'(?:2048)?(?:请|再|然后|接着|帮我|先|按|向|往|朝|连续)*(左|右|上|下|left|right|up|down)(?:边|键)?(?:移动|滑动|走|移|滑|按)?(?:1下|([1-9])(?:次|步|格|下))?')
    keys=[]
    while s and len(keys)<24:
        m=token.match(s)
        if not m:return ''
        keys.extend([dict(left='左',right='右',up='上',down='下').get(m[1],m[1])]*int(m[2] or 1))
        s=s[m.end():]
    return '' if s or len(keys)>24 else ''.join(keys)

class Manual:
    def __init__(self,a):
        self.a=a;self.w=a.w;self.enabled=None;self.epoch=0;self.queue=[];self.pairs=[];self.held=None;self.busy=False
    def mode(self):
        u=self.w.web.url()
        if u.scheme()!='https':return ''
        if self.a.player.here():return 'tiles'
        if u.host()=='playstrategy.org' and u.path().rstrip('/')=='/analysis/xiangqi':return 'chess'
        if u.host()=='toea.com' and u.path().rstrip('/')=='/gomoku':return 'gomoku'
        if self.enabled==(self.w.gen,self.w.web):return 'keys'
        return ''
    def cancel(self):
        self.epoch+=1;self.queue.clear();self.busy=False
        if self.held:
            obj,pos=self.held;self.held=None
            try:QTest.mouseRelease(obj,Qt.LeftButton,Qt.NoModifier,pos)
            except RuntimeError:pass
    def handle(self,text,source):
        t=re.sub(r'[\s，。！!、,.]','',text).upper()
        if t in ('开启方向控制','关闭方向控制') and self.w.web.url().scheme()=='https':
            self.cancel();self.enabled=(self.w.gen,self.w.web) if t.startswith('开') else None
            return '本页方向键已开启，换页失效。' if self.enabled else '已关闭本页自定义方向控制。'
        mode=self.mode()
        if not mode:return ''
        if mode in ('keys','tiles'):
            cmds=list(parse(text))
        elif mode=='gomoku':
            t=t.replace('天元','H8').replace('正中间','H8').replace('中心','H8')
            m=re.fullmatch(r'(?:落子|下在|下|落在)?([A-O])([1-9]|1[0-5])',t)
            cmds=[m[1]+m[2]] if m else []
        else:
            t=t.translate(str.maketrans('一二三四五六七八九','123456789'))
            cmds=[t] if re.fullmatch('[车马象相士仕将帅炮兵卒][1-9][平进退][1-9]',t) else []
        if not cmds:return ''
        now=time.monotonic()
        self.pairs=[p for p in self.pairs if now-p[0]<4 and p[3]==self.w.gen]
        accepted=[]
        for cmd in cmds:
            if source!='text':
                other=next((p for p in self.pairs if p[1]==cmd and p[2]!=source),None)
                if other:self.pairs.remove(other);continue
                self.pairs.append((now,cmd,source,self.w.gen))
            accepted.append(cmd)
        if not accepted:return '口令已处理'
        if self.busy and not self.current():self.cancel()
        if len(self.queue)+len(accepted)>24:return '等待执行的口令过多，请稍后再试。'
        self.a.player.stop()
        self.queue.extend(accepted)
        if not self.busy:
            self.busy=True;self.epoch+=1;self.gen=self.w.gen;self.view=self.w.web;self.kind=mode
            self.initial=self.view.url().toString().split('#')[0]
            self.view.setFocus();self.next()
        return ' → '.join(accepted)
    def current(self):
        if self.kind=='chess' and self.view is self.w.web and not self.view.page().isLoading() and self.view.url().toString().split('#')[0]==self.initial:
            self.gen=self.w.gen  # Analysis updates the move number in the fragment.
        return self.gen==self.w.gen and self.view is self.w.web and self.mode()==self.kind and self.view.isVisible() and not self.w.isMinimized() and not QApplication.activeModalWidget() and (QApplication.platformName()=='offscreen' or self.w.isActiveWindow())
    def guard(self,fn):
        ep=self.epoch
        def cb(*args):
            if ep!=self.epoch or not self.busy:return
            if not self.current():return self.cancel()
            fn(*args)
        return cb
    def later(self,ms,fn):QTimer.singleShot(ms,self.guard(fn))
    def read(self,expr,fn):
        if self.kind!='chess':return self.w.js(expr,self.guard(fn))
        import json
        cb=self.guard(fn)
        self.view.page().runJavaScript('JSON.stringify(('+expr+') ?? null)',1,lambda raw:cb(json.loads(raw) if raw else None))
    def done(self,msg):
        self.a.say(self.cmd+' · '+msg,speak=False)
        if self.queue:self.next()
        else:self.busy=False
    def next(self):
        self.cmd=self.queue.pop(0)
        self.read(SENSE,self.prepare)
    def prepare(self,d):
        if not d:return self.done('请先退出输入框或弹窗')
        self.obj=self.view.focusProxy() or self.view
        if self.kind=='chess':
            return self.later(120,lambda:self.read(XQ,self.chess))
        if self.kind=='gomoku':
            self.sel=f"document.querySelector('.gmk-board button[aria-label^=\"{self.cmd},\"]')"
            return self.read("(()=>{let e="+self.sel+";if(!e||!e.ariaLabel.endsWith(', empty')||e.ariaDisabled==='true')return false;e.click();return true})()",self.stone)
        if self.kind=='tiles':
            from tile_player import BOARD
            self.expr=BOARD;return self.read(BOARD,self.arrow)
        self.expr=SENSE;self.arrow(d)
    def stone(self,ok):
        if not ok:return self.done('位置不可用')
        self.later(85,lambda:self.read(self.sel+'?.ariaLabel',lambda x:self.done('已落子' if x and x.endswith(' stone') else '未确认落子')))
    def arrow(self,d):
        if not d or d.get('over') or d.get('editing'):return self.done('棋盘未就绪')
        QTest.keyClick(self.obj,ARROWS[self.cmd])
        self.later(145,lambda:self.read(self.expr,lambda x:self.done('已检测到变化' if x and d!=x else '已按键，未检测到变化')))
    def chess(self,d):
        pos=locate(d['fen'],self.cmd) if d else None
        if not pos:return self.done('请检查走法、棋盘方向和行棋方')
        x,y,u,v=pos
        point=lambda i,j:QPoint(round(d['x']+d['w']*(i+.5)/9),round(d['y']+d['h']*(j+.5)/10))
        p,q=point(x,y),point(u,v)
        def press(ok):
            if not ok:return self.done('棋盘被遮挡')
            self.held=(self.obj,p)
            QTest.mousePress(self.obj,Qt.LeftButton,Qt.NoModifier,p)
            self.later(140,check_dest)
        def check_dest(n=0):
            self.read(f"!!document.elementFromPoint({q.x()},{q.y()})?.closest('cg-board .move-dest')",lambda ok:move(ok,n))
        def move(ok,n):
            if not ok and n<6:return self.later(75,lambda:check_dest(n+1))
            if not ok:
                self.cancel();return self.a.say('未检测到合法落点，已停止。',speak=False)
            QTest.mouseMove(self.obj,q);self.later(155,release)
        def release():
            self.held=None;QTest.mouseRelease(self.obj,Qt.LeftButton,Qt.NoModifier,q)
            self.later(100,lambda:self.read(XQ,verify))
        def verify(after,tries=0):
            if tries<18 and (not after or after['fen']==d['fen']):
                return self.later(90,lambda:self.read(XQ,lambda result:verify(result,tries+1)))
            g=grid(after['fen']) if after else []
            ok=g and g[v][u]==grid(d['fen'])[y][x] and g[y][x]=='.'
            self.done('棋谱已核对' if ok else '棋谱未确认')
        self.read(f"!!document.elementFromPoint({p.x()},{p.y()})?.closest('cg-board')",press)

