"""识别公开调研请求，限制自动导航范围，提取可核对的页面摘录。"""
import re
from urllib.parse import unquote
from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEnginePage

PRIVATE = re.compile(r'密码|验证码|账号|登录|我的|简历|订单|密钥|身份证|住址|电话|邮箱|投递|付款|下单|转账|发消息|提交|删除|上传|下载|token|@|\d{8,}', re.I)
PINNED = re.compile(r'只(?:在|用|查|看|允许)|仅(?:在|用|限|查)|指定|必须|不(?:能|许|要|可)换|官网|https?://|\.[a-z]{2,}\b|(?:在|去|通过).{1,24}(?:上查|搜索|查询|查看|找一下)', re.I)


def public_goal(text):
    text = text.strip(' 。！!？?')
    if re.match(r'^(?:请|帮我)*(?:打开|关闭|访问|记住|添加任务|新建任务|读取|填写|筛选|选择|生成报告|查看任务|查看记忆|查找任务)', text):
        return None
    if PRIVATE.search(text) or re.search(r'只(?:在|用|查|看|允许)|仅(?:在|用|限|查)|不(?:能|许|要|可)换', text):
        return None
    flexible = re.search(r'不限来源|可以换(?:站|网站|来源)|允许换(?:站|网站|来源)|不行就换', text)
    if PINNED.search(text) and not flexible:
        return None
    if re.match(r'^(?:请|帮我|麻烦|你|给我|能否|可以|先|自动|我想知道|请你)*(?:查|搜一下|找一下|找找|看看|调研|研究|调查|核实|了解一下|对比|比较|公开搜索|联网|检索|搜集).+', text):
        return text
    if flexible or text.startswith(('我想知道','想了解','帮我找','请问')) or re.search(r'(?:多少钱|什么时候|是哪年|哪一年|是什么|有哪些|为什么|怎么回事|比分|赛果|价格|报价)$', text):
        return text


def public_url(raw):
    from navigation import safe
    if not isinstance(raw, str) or not raw.startswith('https://') or len(raw) > 800:
        return None
    u = QUrl(raw, QUrl.StrictMode)
    host = u.host().rstrip('.')
    if not safe(u) or u.port(443) != 443 or u.userInfo() or '@' in u.authority():
        return None
    if not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}', host) or host.endswith(('.local','.localhost','.internal','.lan','.home','.test')):
        return None
    if re.search(r'login|sign-?in|oauth|checkout|cart|purchase|submit|download|unsubscribe|token[=/]|password|session=|\.exe\b|\.zip\b', unquote(raw), re.I):
        return None
    u.setFragment(None)
    return u


class ResearchPage(QWebEnginePage):
    """只读调研使用临时配置；主框架重定向也须符合公开地址要求。"""
    def acceptNavigationRequest(self, url, kind, main):
        if main:
            return bool(public_url(url.toString())) and kind != self.NavigationType.NavigationTypeFormSubmitted
        return True


EXTRACT = r"""
    const bing = ['www.bing.com','cn.bing.com','bing.com'].includes(location.hostname)
        && location.protocol === 'https:' && location.pathname === '/search';
    const results = bing && document.querySelector('#b_results');
    const root = results || document.querySelector('article,main,[role=main]') || document.body;
    const text = root.innerText.replace(/\s+/g,' ').trim().slice(0,3800);
    const links = [], seen = new Set();
    for (const a of root.querySelectorAll(bing ? '.b_algo h2 a[href]' : 'a[href^="/"],a[href^="https://"]')) {
        if (!vis(a) || !a.checkVisibility({checkOpacity:true}) || a.closest('[hidden],[inert],[aria-hidden=true],[download]')
            || a.username || a.password || a.protocol !== 'https:' || a.href.length > 4096) continue;
        const label = a.innerText.trim();
        if (!label || /[?@]|\d{8,}/.test(label)) continue;
        let url = new URL(a.href);
        // 只在必应结果标题中本地解包标准跳转，绝不请求跟踪地址。
        if (bing && ['www.bing.com','cn.bing.com','bing.com'].includes(url.hostname) && url.pathname === '/ck/a') {
            const values = url.searchParams.getAll('u');
            if (url.port || values.length !== 1 || !/^a1[\w-]+={0,2}$/.test(values[0])) continue;
            try {
                const bytes = atob(values[0].slice(2).replace(/-/g,'+').replace(/_/g,'/'));
                const raw = new TextDecoder('utf-8',{fatal:true}).decode(Uint8Array.from(bytes,c=>c.charCodeAt(0)));
                if (!raw.startsWith('https://') || /[\x00-\x20\\]/.test(raw)) continue;
                url = new URL(raw);
            } catch { continue; }
        }
        if (url.protocol !== 'https:' || url.username || url.password || url.port) continue;
        if ([...url.searchParams.keys()].some(k=>! /^(utm_(source|medium|campaign|term|content|id)|gclid|fbclid|msclkid)$/i.test(k))) continue;
        url.search = ''; url.hash = '';
        if (url.href.length > 800 || seen.has(url.href)) continue;
        seen.add(url.href);
        links.push([label.slice(0,60), url.href]);
        if (links.length >= 36) break;
    }
    return {text,links,found:bing ? links.length>0 : text.length>40};
"""


def snapshot(data):
    if data.get('state'):
        return dict(text='', links=[])
    text = data.get('text','')
    text = re.sub(r'[\w.+-]+@[\w.-]+|\b\d{8,}\b', '[已隐藏]', text)
    links = [(name, url) for name, url in data.get('links', [])
             if public_url(url) and not re.search(r'[?#@]|\d{8,}', unquote(url + ' ' + name))][:12]
    return dict(text=text, links=links)

