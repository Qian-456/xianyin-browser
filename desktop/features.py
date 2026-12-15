"""One target and one action. No application-specific coordinates or learned answers."""
from dataclasses import dataclass
import re

# Process identities from the existing local launch inventory, not control selectors.
APPS = {
    'WPS':('wps.exe',), 'LibreOffice':('soffice.bin',), 'Markdown':('marklite.exe',),
    '360压缩':('360zip.exe',),'毒霸看图':('fastpic.exe',),'Chrome':('chrome.exe',),
    'Edge':('msedge.exe',),'360安全浏览器':('360se.exe',),'网址导航':(),
    '豆包':('doubao.exe',),'得到大脑':('得到大脑.exe',),'哔哩哔哩':('哔哩哔哩.exe',),
    '微信':('weixin.exe','wechat.exe'),'企业微信':('wxwork.exe',),'QQ':('qq.exe',),
    '记事本':('notepad.exe',),'Shotcut':('shotcut.exe',),
}
ALIASES = {s.casefold():s for s in APPS}
ALIASES.update({'谷歌浏览器':'Chrome','googlechrome':'Chrome','microsoftedge':'Edge',
                '360浏览器':'360安全浏览器','b站':'哔哩哔哩','wpsoffice':'WPS',
                'marklite':'Markdown','markdown编辑器':'Markdown'})
# Exact accessible names after removal of mnemonics and shortcut suffixes.
LABELS = {
    '搜索框':('搜索','查找','搜索框','搜索栏','search','find','搜索内容'),
    '设置':('设置','选项','偏好设置','settings','preferences','options'),
    '菜单':('菜单','主菜单','更多','更多选项','menu','main menu','more','更多功能','更多菜单','应用菜单','app menu','more options',
             '自定义及控制googlechrome','自定义和控制googlechrome','自定义及控制chrome','自定义及控制谷歌浏览器','设置及其他','settings and more','customize and control google chrome'),
    '文件':('文件','file'),'开始':('开始','home'),'插入':('插入','insert'),
    '布局':('布局','页面布局','layout'),'格式':('格式','format'),
    '工具':('工具','tools'),'视图':('视图','查看','view'),
    '编辑':('编辑','edit'),'帮助':('帮助','help'),'审阅':('审阅','review'),
    '主页':('主页','首页'),'新建':('新建','new'),'打开文件':('打开文件','打开','open','open file'),
    '下载记录':('下载','下载记录','下载管理','downloads'),
    '历史记录':('历史记录','历史','history'),'收藏夹':('收藏','收藏夹','favorites','书签','bookmarks'),
    '扩展程序':('扩展','扩展程序','extensions'),'新标签页':('新标签页','新建标签页','new tab'),
    '地址栏':('地址栏','地址和搜索栏','地址栏和搜索栏','address and search bar'),
    '通讯录':('通讯录','联系人','contacts'),'会话':('聊天','消息','会话','chats'),
    '新对话':('新对话','新建对话','开启新对话','new chat'),
    '笔记':('笔记','我的笔记','notes'),'目录':('目录','目录树'),
    '播放列表':('播放列表','playlist'),'缩放':('缩放','zoom'),'预览':('预览','preview'),
    '表格':('表格','工作簿','电子表格','calc'),'演示':('演示','演示文稿','幻灯片','ppt','impress'),
    '文字':('文字','文档','文字文档','writer'),
}
# Extra discovery labels are lookup-only. They do not grant permission to invoke.
READ_ONLY = {
    '返回':('后退','返回','back','go back'),'前进':('前进','forward','go forward'),
    '刷新':('刷新','重新加载','reload','refresh','reload this page','重新加载此页'),
    '收藏此页':('收藏此页','添加书签','bookmark this tab','为此标签页添加书签'),
    '侧边栏':('侧边栏','侧栏','side bar','sidebar','侧边栏菜单'),
    '页面设置':('页面设置','page setup'),'打印预览':('打印预览','print preview'),
    '全屏':('全屏','全屏显示','full screen','fullscreen'),
    '放大':('放大','zoom in'),'缩小':('缩小','zoom out'),
    '窗口':('窗口','window'),'关于':('关于','about'),'语言':('语言','language'),
    '主题':('主题','theme'),'外观':('外观','appearance'),'反馈':('反馈','feedback'),
    '查找按钮':('查找按钮','搜索按钮','search button','find button'),
    '模板':('模板','templates'),'最近文件':('最近文件','recent files','最近打开','最近文档'),
    '导航':('导航','navigation'),'大纲':('大纲','outline'),'附件':('附件','attachments'),
    '工作台':('工作台','工作区','workspace'),'推荐':('推荐','recommendations'),
    '发现':('发现','discover'),'关注':('关注','following'),'动态':('动态','动态消息'),
    '视频':('视频','videos'),'直播':('直播','live'),'音乐':('音乐','music'),
    '图片':('图片','images'),'文件管理':('文件管理','文件管理器','file manager'),
    '通知':('通知','notifications'),'日历':('日历','calendar'),'阅读':('阅读','reading'),
    '用户指南':('使用说明','使用指南','用户指南','user guide'),
    '排序':('排序','sort'),'筛选':('筛选','filter'),'属性':('属性','properties'),
}
LABELS.update(READ_ONLY)
WINDOWS = {'切换到':'切换','切回':'切换','切到':'切换','显示':'切换',
           '最小化':'最小化','最大化':'最大化','还原':'还原','恢复':'还原'}
KEYS = {''.join(key.split()).casefold():name for name,values in LABELS.items() for key in (name,*values)}
KEYS.update({'功能':'功能','功能列表':'功能','有哪些功能':'功能','可用功能':'功能','入口':'功能',
             '功能入口':'功能','设置页':'设置','设置页面':'设置'})


@dataclass(frozen=True)
class Request:
    app: str
    action: str
    feature: str = ''


def app_name(s):
    return ALIASES.get(''.join(s.split()).casefold())


def parse(text,context=None):
    s = re.sub(r'^(?:桌面)?(?:请你?)?(?:帮我|给我)?(?:然后|接着|再)?','',
               ''.join(text.strip(' 。！!？?').split()).casefold())
    if len(s)>80:
        return None
    # Closing always needs a named application, never inferred context.
    if not text.rstrip().endswith(('?', '？')):
        quit_app = re.fullmatch(r'(?:彻底)?退出(.+)|把(.+?)(?:彻底)?退出',s)
        if quit_app:
            app = app_name(quit_app[1] or quit_app[2])
            return Request(app,'退出') if app and APPS[app] else None
        close = re.fullmatch(r'(?:关闭|关掉|关了|关)(.+?)(?:的?窗口)?|把(.+?)(?:的?窗口)?(?:关闭|关掉|关了|关上)',s)
        if close:
            app = app_name(close[1] or close[2])
            if app and APPS[app]:
                return Request(app,'关闭')
            return None
    file_action = re.fullmatch(r'用(.+?)(打开文件|导出pdf|导出xlsx|导出docx)',s)
    if file_action:
        target = app_name(file_action[1])
        if target and (file_action[2]=='打开文件' or target=='LibreOffice'):
            return Request(target,'文件接口',file_action[2])
        return None
    verb = re.match(r'切换到|切回|切到|最小化|最大化|还原|恢复|显示|打开|启动|找到|查找|定位|查看|列出|进入|在|把',s)
    op = verb[0] if verb else ''
    s = s[len(op):]
    match = next((k for k in sorted(ALIASES,key=len,reverse=True) if s.startswith(k)),None)
    app = ALIASES[match] if match else context
    if not app:
        return None
    rest = s[len(match):] if match else s
    if not match and rest.startswith('它的'):
        rest = rest[2:]
    rest = re.sub(r'^(?:窗口)?(?:里面|中|里|的)?[，,]?(?:然后|再)?','',rest)
    second = re.match(r'打开|找到|定位|查看|列出|进入|最大化|最小化|还原',rest)
    if second and rest not in KEYS:
        op = second[0]
        rest = rest[len(op):]
    if op in WINDOWS and rest in ('','它','窗口') and (match or op not in ('显示','切换到')):
        return Request(app,WINDOWS[op])
    if not rest or not op and not match:
        return None
    if op in ('查看','列出','查找') and rest in ('接口','可用接口','直接接口','版本'):
        return Request(app,'查询','版本' if rest=='版本' else '接口')
    feature = KEYS.get(rest)
    if not feature:
        return None
    if not op and feature!='功能':
        return None
    if feature=='功能':
        return Request(app,'列出')
    if op not in ('打开','启动','进入','找到','查找','定位','查看','列出','显示',''):
        return None
    if op in ('找到','查找','定位','查看','列出'):
        return Request(app,'找到',feature)
    if feature in READ_ONLY:
        return None
    if app in ('WPS','LibreOffice') and feature in ('表格','演示','文字'):
        if app=='WPS' and feature=='文字':
            return None  # Existing Writer session owns this command.
        return Request(app,'组件',feature)
    return Request(app,'打开',feature)
