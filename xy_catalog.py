"""Single source of paths, option shapes and discovery metadata."""
from dataclasses import dataclass
from importlib.util import find_spec
import os
from pathlib import Path


@dataclass(frozen=True)
class Command:
    title: str
    options: tuple
    mode: str
    check: str
    dependency: str = ''


GROUPS = {'': '弦音能力'}
COMMANDS = {}


def group(path, title, rows, *, local=False, check='看原窗口反馈，requested 仅表示已请求', dep=''):
    GROUPS[path] = title
    for name, text, arguments, *extra in rows:
        opts = (('root',) if local and not path.startswith('assistant') else ()) + tuple(arguments.split())
        key = path + '.' + name
        if key in COMMANDS:
            raise ValueError(key)
        COMMANDS[key] = Command(text, opts, 'local' if local else 'session',
                                extra[0] if extra else check, dep)


GROUPS.update(office='办公文档', web='网页操作', desktop='桌面应用', assistant='助手')
GROUPS.update({'office.ppt':'PPT 演示文稿', 'office.sheet':'Excel / Calc 表格',
               'office.doc':'Word / Writer 文档'})
for path, name, fmt in [('ppt.text','PPT 文字','弦音简版 PPTX'),
                        ('sheet.ods','表格内容','受支持的 ODS'),
                        ('doc.odt','文字内容','受支持的 ODT')]:
    group('office.' + path, name, [
        ('read','读取' + fmt,'src','返回页、表或段落'),
        ('replace','在副本替换唯一完整文本 · ' + fmt,'src dst old new','对照原文回读新文本')
    ], local=True)

group('office.ppt.edit','PPTX 结构化编辑',[
    ('title','修改唯一标题占位符，可参考另一页标题样式','src dst slide text style_from?'),
    ('content','修改唯一正文占位符','src dst slide text'),
    ('table-row','替换整行文字，拒绝合并单元格，多表需指定表','src dst slide row values table?')
], local=True, check='副本重新载入并比较目标文字，不核验排版', dep='pptx')
group('office.sheet.report','电子表格报表',[
    ('from-csv','UTF-8 CSV 分组汇总为 ODS','src dst group_by amount minimum?',
     '核对汇总与明细、行数和合计')
], local=True)
group('office.export','LibreOffice 转换',[
    ('pdf','ODT/ODS/ODP/PPTX/DOCX/XLSX 导出 PDF','src dst'),
    ('docx','ODT 转 DOCX','src dst'), ('xlsx','ODS 转 XLSX','src dst')
], local=True, check='检查导出文件结构，不核验渲染', dep='LibreOffice')
group('office.doc.wps','WPS 文字',[
    ('launch','启动 WPS 文字',''), ('new','新建文档',''),
    ('write','写入空文档','text'), ('append','追加正文','text'),
    ('save','另存到文档目录并检查 DOCX，名称不带扩展名','name')
])
group('office.suite','办公组件',[
    ('wps','打开 WPS 组件','component'), ('libreoffice','打开 LibreOffice 组件','component')
])

group('file','文件管理',[
    ('inspect','工作区状态（最多 300 项）','','返回目录条目'),
    ('mkdir','创建目录','dst','检查目录存在'),
    ('write-text','新建 TXT','dst text','回读文字'),
    ('copy','复制小文件','src dst','逐字节比较'),
    ('move','移动文件或目录，原路径消失','src dst','核对原路径和目标身份'),
    ('notes','查看笔记清单','src','返回标题和待办摘要')
], local=True)
group('file','文件管理',[('open','打开桌面目标','name')])
group('file.zip','ZIP 压缩',[
    ('pack','新建归档','files dst'), ('inspect','检查归档','src')
], local=True, check='回读 ZIP 并检查 CRC')
group('media','媒体',[('inspect','检查媒体','src','返回图片或视频信息')],local=True)
group('media.shotcut','Shotcut 工程',[
    ('build','生成 25 fps MLT 工程','clips dst','回读时间线，不执行渲染'),
    ('inspect','读取 MLT 时间线','src','返回素材和帧区间')
],local=True)
group('web.tab','标签页',[
    ('new','新建标签页',''),('switch','切换标签页','index'),
    ('close','关闭指定标签页','index'),('restore','恢复最近关闭的页面','')
])
group('web.page','页面',[
    ('open','访问安全 HTTPS 地址','url'), ('query','搜索公开网页','query'),
    ('inspect','观察当前页',''), ('read','按字段规则读取页面',''),
    ('find','页内查找','text'), ('scroll','上下翻页','direction'),
    ('bookmark','收藏本页',''), ('export-pdf','保存本页为 PDF，弹出文件选择',''),
    ('handoff','转交网址，不能自动带回结果','browser')
])
group('web.link','链接',[('enumerate','列出链接',''),('follow','打开匹配链接','name')])
group('web.form','表单控件',[
    ('inspect','查看控件',''), ('filters','查看筛选项',''),
    ('fill','填写日期、数字或搜索字段，需窗口确认','field value'), ('select','选择单选下拉项，需窗口确认','field value'),
    ('batch','批量填写','fields'), ('filter','设置筛选','fields'),
    ('candidate','点选候选','name'), ('date','点选日期','date'),
    ('verify','复用表单回读检查预期值','fields')
],check='看回调；点选不代表提交成功，切页后需重新观察')
group('web.research','网页研究',[
    ('query','公开网页搜索，不启动实验规划模型','query'),
    ('resume','人工处理后复查',''), ('cancel','取消查询','')
])
group('web.collect','数据采集',[
    ('pick','进入字段选取',''), ('save-rule','保存当前规则配置',''),
    ('forget','清除本站规则',''), ('scan','按规则采集',''),
    ('verify','重新采集并运行内置核查',''), ('copy','复制已核查行到剪贴板',''),
    ('report','整理本页报告',''), ('download','下载支持的公开资料','source'),
    ('translate-paper','翻译最近下载的论文','')
])
group('web.demo','已适配页面演示',[
    ('manual','发送受支持的手动指令','command'), ('play','启动现有演示','command'),
    ('stop','停止演示','')
])
group('desktop.app','应用',[
    (k,n,'app') for k,n in [('version','查询版本'),('interfaces','查询接口'),
    ('launch','启动'),('switch','切换'),('close','关闭应用'),('open-file','选择并打开文件')]
])
group('desktop.feature','应用功能',[
    ('enumerate','列出入口','app'), ('locate','定位功能','app feature'), ('open','打开允许的功能','app feature')
])
group('desktop.window','窗口',[
    ('minimize','最小化','app'), ('maximize','最大化','app'), ('restore','还原','app'),
    ('enumerate','列出窗口',''), ('bind','绑定上次列出的窗口','index'),
    ('preview','预览已绑定窗口',''), ('controls','检查 UIA 控件','')
])
group('desktop.notepad','已绑定测试记事本',[
    ('inspect','读取内容','mode?'),('replace-line','替换指定行','line text mode?'),
    ('quick-input','后台快速输入，弹出对话框','line'),('background-copy','后台导出 TXT 副本','')
])
group('desktop.skill','桌面技能',[('show','查看技能',''),('clear','确认清除技能','')])
group('desktop','桌面应用',[('cost','查看近期成本','')])
group('assistant.voice','通话',[('interrupt','打断当前操作',''),('end-call','挂断','')])
for k,v in [('task','任务'), ('memory','记忆')]:
    group('assistant.'+k,v,[('add','添加'+v,'text'),('show','查看'+v,'')])
group('assistant.session','近期对话',[('resume','继续之前的任务',''),('clear','清除近期对话','')])
group('assistant.calc','本地计算',[
    ('compare','比价，例如 甲=29+3;乙=26+5','text'), ('date','日期，例如 2027-01-01 +7','text'),
    ('interval','间隔，例如 2027-01-01 2027-01-08','text')
],local=True,check='返回计算结果')

HINTS = dict(root='隔离单写者目录',src='相对源路径',dst='相对新路径，不覆盖',
             slide='页码，从 1 起',style_from='参考标题页码，从 1 起',row='行号，从 1 起',
             table='表序号，从 1 起',index='序号，从 1 起',line='行号，从 1 起',
             values='JSON 字符串数组，每列一个值',files='JSON 相对路径数组',
             clips='JSON 数组，每项 [相对路径,起始秒,结束秒]，不含结束帧',
             fields='JSON 对象，字段名映射到字符串值',component='文字 / 表格 / 演示',
             mode='混合 / 视觉 / 学习',direction='up / down',browser='Chrome / Edge',
             group_by='分组列名',amount='金额列名',minimum='最低金额',old='原文',new='替换文本',
             app='已支持的应用名',feature='功能名',field='字段名',value='字段值',text='文本',
             source='GitHub 仓库地址、arXiv 编号或 JOSS DOI',url='HTTPS 地址',date='日期',
             query='公开关键词',command='现有演示指令',name='目标名称')


group('office','办公文档',[
    ('session','连接已打开的 XLSX 和 PPTX，按行接收 JSON，自动沿用目标','backend pipe?',
     '直接修改打开的文档，可能触发自动保存。write 和 text 回读，其他修改仅 requested。输入 {"op":"list"} 查看连接。')
],local=True)
HINTS['pipe']='LibreOffice 已有本机 UNO 管道名，仅该后端需要'

for family, title, rows in [
    ('sheet','原生表格 XLSX',[
        ('read','读取矩形区域','range'),
        ('write','批量写入文字或数字','range values'),
        ('formula','单格写入汇总公式并重算','range formula'),
        ('style','设置区域字体与对齐','range bold size align'),
        ('format','设置数字格式','range format'),
        ('sort','区域按指定数值列排序，不含标题','range column order'),
        ('clear','清空区域内容，保留格式','range'),
        ('rename','重命名工作表','name')]),
    ('ppt','原生演示 PPTX',[
        ('read','列出对象名称和文字',''),
        ('text','替换文本框或占位符的全部文字','shape text'),
        ('style','设置文字字号、粗体和对齐','shape bold size align'),
        ('move','移动对象到指定坐标','shape x y'),
        ('table-cell','写入表格单元格','shape row column text'),
        ('notes','替换演讲者备注正文','text'),
        ('add-slide','追加一页并写入文本框','text')])
]:
    group('office.'+family+'.native',title,[
        (name,label,'backend visible? src '+('' if name=='read' else 'dst ')+
         ('' if name=='add-slide' else ('sheet? ' if family=='sheet' else 'slide? '))+opts,
         '仅读取临时副本' if name=='read' else '原生软件保存测试副本，回读目标后交付新文件')
        for name,label,opts in rows],local=True)

HINTS.update(visible='yes / no，默认 no。显示临时副本，勿手动编辑，完成后自动关闭',
             backend='microsoft / wps / libreoffice，需安装指定软件',
             sheet='工作表序号，从 1 开始，默认 1', shape='read 返回的唯一对象名',
             range='A1 或 A1:B3，最多 10000 格', formula='例如 =SUM(B2:B5)，支持 SUM、AVERAGE、MIN、MAX、COUNT',
             bold='yes / no',size='字号，6 到 96 磅',align='left / center / right',
             format='0 / 0.00 / 0% / 0.00% / #,##0.00',column='区域内列号，从 1 开始',
             order='asc / desc',x='距左侧磅数',y='距上侧磅数')

def describe(path, active, group=False, brief=False):
    if group:
        prefix = path + '.' if path else ''
        items = []
        for key in sorted(GROUPS.keys() | COMMANDS.keys()):
            if not key.startswith(prefix) or not key or '.' in key[len(prefix):]:
                continue
            if key in GROUPS:
                items.append(dict(name=key[len(prefix):], title=GROUPS[key], type='group', status='browse'))
            else:
                items.append(describe(key, active, brief=True))
        return dict(path=path, items=items)
    spec = COMMANDS[path]
    status = 'ready'
    if spec.mode == 'session' and not active:
        status = 'session_required'
    elif spec.dependency == 'pptx' and not find_spec('pptx'):
        status = 'missing_dependency'
    elif spec.dependency == 'LibreOffice' and not (
            Path(os.environ.get('ProgramFiles','C:/Program Files'))/'LibreOffice/program/soffice.com').is_file():
        status = 'check_installation'
    result = dict(name=path.split('.')[-1], title=spec.title, type='command', status=status)
    if not brief:
        result.update(path=path, requires=spec.dependency or ('xy session，使用当前窗口' if spec.mode=='session' else '本机'),
                      options={'--'+o.rstrip('?').replace('_','-'):
                               dict(required=not o.endswith('?'), hint=HINTS[o.rstrip('?')]) for o in spec.options},
                      check=spec.check, output='JSON；会话操作可能需要在窗口确认并等待反馈')
    if not brief and '.native.' in path:
        result['requires']='已安装的指定套件及 COM 或 UNO，PPT 另需 python-pptx'
        if path.endswith('.write'):
            result['options']['--values']['hint']='二维 JSON 数组，大小与区域一致'
    return result
