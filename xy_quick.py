"""Full commands only. Fuzzy capability discovery never grants dispatch."""
import re

SITES = {'必应':'https://www.bing.com/', 'bing':'https://www.bing.com/',
         '谷歌':'https://www.google.com/', 'google':'https://www.google.com/',
         'github':'https://github.com/', '哔哩哔哩':'https://www.bilibili.com/',
         'b站':'https://www.bilibili.com/', 'python官网':'https://www.python.org/'}
DATE = r'(\d{4}-\d\d-\d\d)'
UNSAFE = re.compile(r'然后|接着|并且|并|再|之后|告诉我|回答|总结|打开|点击|取消|不要|别搜|邮件|'
                    r'密码|验证码|支付|转账|删除|发送|提交|登录|隐私|我的|账号|身份证|'
                    r'私人|信用卡|银行卡|身份证|地址簿|手机号|通讯录|邮箱|password|token|secret|api.?key|\d{7}',re.I)


def match(text,*,speech=False):
    if not isinstance(text,str) or not 1<=len(text)<=400 or not text.isprintable():
        return
    t = re.sub(r'^(?:请)?(?:帮我)?\s*','',text.strip()).removesuffix('。').strip()
    m = re.fullmatch(r'(?:打开|访问)\s*(.+)',t)
    if m:
        target = m[1].casefold()
        if target in ('邮箱','谷歌邮箱','gmail'):
            return ['assistant','chrome','open','--target','邮箱']
        if target in SITES:
            return ['assistant','chrome','visit','--url',SITES[target]]
        if not speech and re.fullmatch(r'https://[A-Za-z0-9.-]+/?',m[1]):
            return ['assistant','chrome','visit','--url',m[1]]
        return
    m = re.fullmatch(r'(?:日期\s*)?'+DATE+r'\s*([+-])\s*(\d{1,5})天?',t)
    if m:
        return ['assistant','calc','date','--text',m[1]+' '+m[2]+m[3]]
    m = re.fullmatch(DATE+r'\s*(\d{1,5})天(后|前)(?:是几号|是哪天)?[？?]?',t)
    if m:
        return ['assistant','calc','date','--text',m[1]+(' +' if m[3]=='后' else ' -')+m[2]]
    m = re.fullmatch(r'(?:间隔\s*)?'+DATE+r'(?:\s*到\s*|\s+)'+DATE+r'(?:相隔几天|有几天)?[？?]?',t)
    if m:
        return ['assistant','calc','interval','--text',m[1]+' '+m[2]]
    if t.startswith('比价 ') and '=' in t and not UNSAFE.search(t):
        return ['assistant','calc','compare','--text',t[3:]]
    if speech:
        return
    m = re.fullmatch(r'(?:用)?(?:必应|Bing)?(?:搜索|搜一下|搜一搜)\s*([\w .+#-]{1,80})',t,re.I)
    if m and re.match(r'\w',m[1]) and not UNSAFE.search(m[1]):
        return ['assistant','chrome','search','--query',m[1]]


def execute(argv):
    from xy import request
    result = request(argv)
    return dict(result,path='.'.join(argv[:3]))


def message(result):
    if result['status']=='requested':
        return '已向 Chrome 发出请求，尚未核实页面是否加载。'
    if result['status']=='ok' and result['path'].startswith('assistant.calc.'):
        from local_calc import describe
        return describe(result)
    return result.get('hint') or '未能确认操作成功。'+str(result.get('reason',result['status']))


def route(args):
    if args==['--help']:
        return dict(usage='xy do "打开邮箱" 或 xy do "日期 2027-01-01 +7"，办公操作另需 --root --src --dst，表格另需 --sheet')
    if args:
        from xy_quick_office import plan,run
        edit = plan(args[0])
        if edit:
            return run(edit,args[1:])
    if len(args)!=1:
        raise ValueError('请将一条完整指令放在引号内')
    argv = match(args[0])
    if argv:
        return execute(argv)
    from xy_search import search
    text = args[0].strip()
    return dict(status='blocked',reason='no_exact_command',
                suggestions=search([text,'--limit','3'])['items'] if re.search(r'\w',text) and len(text)<=100 else [])
