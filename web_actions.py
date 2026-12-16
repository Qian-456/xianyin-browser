import re
from urllib.parse import quote
from PySide6.QtCore import QUrl
SITES={'nba':'www.nba.com','cars':'www.cars.com','cars.com':'www.cars.com','五子棋':'toea.com/gomoku','中国象棋':'playstrategy.org/analysis/xiangqi','象棋':'playstrategy.org/analysis/xiangqi','2048':'www.2048.org','2048游戏':'www.2048.org','2048的网站':'www.2048.org','2048网站':'www.2048.org','2048小游戏':'www.2048.org','boss直聘':'www.zhipin.com','boss':'www.zhipin.com','波士直聘':'www.zhipin.com','直聘':'www.zhipin.com','百度':'www.baidu.com','github':'github.com','必应':'www.bing.com','b站':'www.bilibili.com','哔哩哔哩':'www.bilibili.com','知乎':'www.zhihu.com','抖音':'www.douyin.com','谷歌':'www.google.com'}
def target(t,demo,engine='bing'):
    t=re.sub(r'^(?:请)?(?:帮我)?(?:打开|访问|前往|进入|跳转到)\s*','',t.strip()).strip(' ：。')
    k=re.sub(r'\s+','',t.lower()).removesuffix('官网')
    if k in ['本地体验','体验页','本地体验页']:return demo
    m=re.fullmatch(r'(?:在)?(百度|必应|谷歌|google|boss直聘|boss|github)?\s*(?:搜索|搜一下|查找|搜)\s*(.+)',t,re.I)
    if m:
        service=(m[1] or ('google' if engine=='google' else '必应')).lower()
        if service in ('谷歌','google'):
            return QUrl('https://www.google.com/search?q='+quote(m[2],safe=''))
        base={'boss':'https://www.zhipin.com/web/geek/job?query=','boss直聘':'https://www.zhipin.com/web/geek/job?query=','github':'https://github.com/search?q=','百度':'https://www.baidu.com/s?wd='}.get(service,'https://www.bing.com/search?q=')
        return QUrl(base+quote(m[2],safe=''))
    t=SITES.get(k,t)
    if not t or len(t)>500 or re.search(r'[\s\\\x00-\x1f]',t):return
    url=QUrl(t if '://' in t else 'https://'+t,QUrl.StrictMode)
    if url.isValid() and url.scheme()=='https' and '.' in url.host() and not url.userInfo() and not '@' in url.authority():return url

VISIBLE=r"""(()=>{
const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
const lines=[];let n,count=0,size=0;
while((n=walker.nextNode())&&count++<12000&&size<1800){
 const s=n.nodeValue.trim(),el=n.parentElement;
 if(!s||!el||el.closest('script,style,noscript,textarea,input,select,form,[contenteditable],[aria-hidden=true],[hidden],[role=textbox]'))continue;
 const range=document.createRange();range.selectNodeContents(n);
 const r=range.getBoundingClientRect();
 if(!r.width||!r.height||r.bottom<=0||r.top>=innerHeight||r.right<=0||r.left>=innerWidth)continue;
 if(!el.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}))continue;
 lines.push(s.slice(0,300));size+=s.length;
}
return (document.title.slice(0,100)+'\n'+lines.join(' · ').slice(0,1800)).trim()
})()"""
def read(w,cb):
    w.js(VISIBLE,lambda s:cb(s if isinstance(s,str) else ''))
def scan_rule(w):
    if w.key() in w.rules:return w.rules[w.key()]
    if w.web.url()==w.assistant.demo and w.mode.currentIndex()==0:return {'sel':'.row .pay'}


