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
group('media.image','静态图片',[
    ('resize','PNG/JPEG 按宽度等比缩放为 PNG','src dst width','重新解码并比对尺寸和像素，不保留工程图层')
],local=True,dep='PIL')
group('file.mail','邮件副本',[
    ('backup','将指定 EML 备份为新 ZIP','files dst','回读文件名、数量和每封原始字节，不连接邮箱')
],local=True)
group('file.settings','配置副本',[
    ('vscode','修改严格 JSON 中的编辑器显示选项','src dst field value',
     '回读 JSON。editor.fontSize 8–72、editor.wordWrap on/off、editor.minimap.enabled true/false'),
    ('vlc','修改 UTF-8 vlcrc 副本','src dst field value',
     '回读配置行。fullscreen、video-on-top、play-and-exit 取 0 或 1，不验证重启')
],local=True)
group('assistant.chrome','Chrome 网页与邮箱实验',[
    ('talk','Chrome 实时语音搜索和网页操作','window? fast?','回车授权和提交，Esc 取消，公开网页片段回传千问'),
    ('visit','在日常 Chrome 打开公开 HTTPS 页面','url','交接请求，页面需另行回读'),
    ('search','必应搜索公开关键词','query','仅请求搜索，请用 links 核对'),
    ('links','列出当前页可用的公开链接','window host confirm query?','确认 READ，最多 40 条'),
    ('follow','按文字与完整目标网址打开链接','window host name url confirm','核对后交接，不执行页面脚本'),
    ('find','在当前页查找文本并定位','window host query confirm','确认 READ，返回命中及上下文'),
    ('controls','列出当前页普通表单字段','window host confirm','确认 READ，不返回输入值'),
    ('fill','填写空白普通文本框','window url field value confirm','确认 APPLY，写后两次核对，不提交'),
    ('choose','选择下拉选项','window url field value confirm','确认 APPLY，核对实际选项'),
    ('toggle','设置复选框状态','window url field value confirm','确认 APPLY，指定 on 或 off'),
    ('radio','选择单选项','window url field confirm','确认 APPLY，仅选中目标项'),
    ('read','当前标签页文本读取','window host confirm query?','确认 READ，最多 8000 字，留在终端'),
    ('scroll','当前页上下滚动','window host direction','up 或 down，比较滚动百分比'),
    ('tabs','列出 Chrome 标签标题与窗口编号','window?','只读，序号从 0 开始'),
    ('current','读取当前标签页标题和域名','window?','多窗口需指定窗口编号'),
    ('select','按序号及完整标题切换标签页','window index title','标题变化时停止'),
    ('write','仅向空白 Gmail 编辑器写入草稿','window confirm','标准输入 JSON，本地检查'),
    ('check','读回当前 Gmail 草稿并核对','window confirm','比对主题和正文'),
    ('save','比对后保存并关闭 Gmail 草稿','window confirm','保存后需重新打开验证'),
    ('drafts','转到 Gmail 草稿列表','window','当前页无编辑器'),
    ('reopen','从草稿列表重开并回读','window confirm','要求主题唯一，回读比对'),
    ('compose','在当前 Gmail 打开空白写信框','window','仅打开，无发送操作'),
    ('open','使用日常 Chrome 打开 Gmail 邮箱','target','只核验启动请求，登录和页面由用户确认'),
    ('voice','终端实时语音打开邮箱并起草邮件','window?','麦克风需本人确认，草稿交接需二次确认，不发送')
],local=True,dep='Windows Chrome + PySide6')
group('assistant.apps','应用能力',[
    ('coverage','按应用查可用路径与缺口，省略应用列出全部','app?','按当前 CLI 目录匹配，不检查安装或运行状态')
],local=True)
group('media','媒体',[('inspect','检查媒体','src','返回图片或视频信息')],local=True)
group('media.shotcut','Shotcut 工程',[
    ('build','生成 25 fps MLT 工程','clips dst','回读时间线，不执行渲染'),
    ('inspect','读取 MLT 时间线','src','返回素材和帧区间')
],local=True)
group('web.tab','标签页',[
    ('new','新建标签页',''),('switch','切换标签页','index'),
    ('close','关闭指定标签页','index'),('restore','恢复最近关闭的页面','')
])
group('web.guide','当前页指引',[
    ('scan','列出视口按钮与链接的临时编号','','返回可见名称和编号，有效 45 秒'),
    ('show','框选当前编号，不点击','target','仅 shown 表示已设置指示框'),
    ('clear','清除指示及编号','','cleared 表示已移除')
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
    ('fill','填写文本、日期、数字或搜索字段，需窗口确认','field value'), ('select','选择单选下拉项，需窗口确认','field value'),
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

group('file','文件管理',[
    ('find','按文件名与本地修改日期查找，可按大小排序','query? date? order? limit?','返回相对路径、字节和本地时间'),
    ('rename','同目录改名','src dst','核对文件身份'),
    ('batch','批量给文件加前缀，返回撤回清单','files prefix','逐项核对身份'),
    ('undo','凭 batch 的 receipt 撤回改名','receipt','核对身份、时间、大小及原名空闲')
],local=True)
group('office.ppt.layout','PPT 页面与对象',[
    ('textbox','插入文本框，坐标和尺寸用毫米','src dst slide x y mm height text'),
    ('notes','追加演讲者备注','src dst slide text'),
    ('inspect','按页列出形状编号、名称、文字与位置','src slide','返回顶层形状，单位毫米'),
    ('background','设置幻灯片纯色背景','src dst slide color'),
    ('style','设置标题或文本框的字号、颜色和粗体','src dst slide shape size? color? bold?'),
    ('reorder','把幻灯片移动到指定页序','src dst slide index')
],local=True,dep='pptx',check='重新打开核对页面或对象')
group('office.sheet.xlsx','Excel 工作表',[
    ('pivot','新工作表生成分组求和数据透视表','src dst sheet area group_by amount name','需 LibreOffice Python，检查透视对象和分组金额'),
    ('chart','创建折线图或柱状图','src dst sheet area cell kind text','回读数据系列和位置'),
    ('copy-range','复制常量区域到空白位置','src dst sheet area target cell'),
    ('inspect','列出工作表名称和范围','src','返回表名和已用范围'),
    ('range','读取矩形区域','src sheet area','返回公式与原值'),
    ('fill','批量写入矩形数据','src dst sheet area matrix'),
    ('formula','自动填充公式并用 LibreOffice 重算','src dst sheet area formula','需 LibreOffice，重开核对公式和数值缓存'),
    ('style','设置区域底色','src dst sheet area color'),
    ('read','读取单元格','src sheet cell'),
    ('write','写入文字或数字','src dst sheet cell value'),
    ('freeze','冻结首行','src dst sheet'),
    ('sort','按列排序简单数据表，保留表头，仅无格式数据行','src dst sheet column order'),
    ('filter','按列精确匹配，隐藏不匹配行','src dst sheet column value')
],local=True,dep='openpyxl',check='读取原值或重开副本核对目标')
group('office.doc.docx','Word 正文段落',[
    ('table','在文末追加表格','src dst matrix','回读新增表格'),
    ('list-items','在文末追加编号或项目符号列表','src dst kind values'),
    ('inspect','查看正文段落编号及样式','src','最多显示前 200 段'),
    ('spacing','设置段落行距倍数','src dst index spacing'),
    ('style','设置段落字号、颜色和粗体','src dst index size? color? bold?'),
    ('font','设置段落字体与磅值','src dst index font size'),
    ('paragraph','设置段落对齐','src dst index align'),
    ('heading','指定标题级别','src dst index level')
],local=True,dep='docx',check='重开核对段落属性和正文')
group('office.ppt.image','PPT 图片，尺寸单位毫米',[
    ('insert','插入图片并等比缩放','src dst slide image x y mm'),
    ('move','移动图片','src dst slide index x y'),
    ('resize','按宽度等比缩放','src dst slide index mm'),
    ('align','相对幻灯片水平对齐','src dst slide index align')
],local=True,dep='pptx',check='重开检查图片位置尺寸')
group('web.search','当前页搜索结果',[('results','按页面顺序提取 HTTPS 标题链接','query?','当前页候选，不保证相关性')])
group('web.element','网页控件',[('locate','定位唯一可见的链接、按钮或字段','name','返回屏幕逻辑坐标，页面变化后需重取'),('click','确认后点击唯一可见的普通按钮','name','仅报告派发，不保证业务完成')])
group('web.page','页面',[
    ('extract','提取可见正文或筛选匹配行','query?','当前页文本，最多 8000 字'),
    ('wait','等待正文含目标文本，最长 10 秒','text','回读是否出现'),
    ('verify','检查正文是否含目标文本','text','回读是否出现')
])
group('desktop.guide','屏幕提示',[
    (k,t,'x y text?','全局逻辑像素，十秒自动清除') for k,t in
    [('circle','圈出位置'),('arrow','箭头指向位置'),('highlight','高亮位置')]
]+[('clear','清除提示','','关闭提示层')])
HINTS = dict(kind='图表 line/column，列表 number/bullet',height='高度毫米',fast='on 启用完整语音转写快捷匹配，默认 off',host='当前网页完整主机名',confirm='读取用 READ，表单用 APPLY，链接用 OPEN，草稿用 DRAFT',window='Chrome 窗口编号',title='预期标签完整标题',target='邮箱、Gmail 或谷歌邮箱',area='A1 或 A1:B5，最多 2000 格',matrix='JSON 二维数组，与范围同形',
             formula='起始格公式，如 =SUM(A2:C2)，按相对引用填充',color='六位十六进制 RGB',
             shape='顶层形状编号，从 1 开始',bold='yes/no',spacing='0.5–5 倍行距',
             sheet='精确表名',cell='A1 地址',column='列字母',order='查询 name/size/time，排序 asc/desc',
             limit='1–300',prefix='文件名前缀',receipt='batch 返回的 JSON 数组',
             align='left/center/right',level='1–9',font='字体名',size='字号 1–200 磅',
             image='相对图片路径',x='横坐标',y='纵坐标',mm='宽度，毫米',width='目标宽度 1–8192 像素',root='隔离单写者目录',src='相对源路径',dst='相对新路径，不覆盖',
             slide='页码，从 1 起',style_from='参考标题页码，从 1 起',row='行号，从 1 起',
             table='表序号，从 1 起',index='序号，从 1 起',line='行号，从 1 起',
             values='JSON 字符串数组，每列一个值',files='JSON 相对路径数组',
             clips='JSON 数组，每项 [相对路径,起始秒,结束秒]，不含结束帧',
             fields='JSON 对象，字段名映射到字符串值',component='文字 / 表格 / 演示',
             mode='混合 / 视觉 / 学习',direction='up / down',browser='Chrome / Edge',
             group_by='分组列名',amount='金额列名',minimum='最低金额',old='原文',new='替换文本',
             app='已支持的应用名',feature='功能名',field='字段名',value='字段值',text='文本',
             source='GitHub 仓库地址、arXiv 编号或 JOSS DOI',url='HTTPS 地址',date='日期',
             query='关键词',command='现有演示指令',name='目标名称')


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

NATIVE_HINTS=dict(visible='yes / no，默认 no。显示临时副本，勿手动编辑，完成后自动关闭',
             backend='microsoft / wps / libreoffice，需安装指定软件',
             sheet='工作表序号，从 1 开始，默认 1', shape='read 返回的唯一对象名',
             range='A1 或 A1:B3，最多 10000 格', formula='例如 =SUM(B2:B5)，支持 SUM、AVERAGE、MIN、MAX、COUNT',
             bold='yes / no',size='字号，6 到 96 磅',align='left / center / right',
             format='0 / 0.00 / 0% / 0.00% / #,##0.00',column='区域内列号，从 1 开始',
             order='asc / desc',x='距左侧磅数',y='距上侧磅数')

def describe(path, active, group=False, brief=False):
    hints = HINTS | NATIVE_HINTS if '.native.' in path or path=='office.session' else HINTS
    if path.startswith('office.ppt.image.') or path=='office.ppt.layout.textbox':
        hints = dict(HINTS,x='距左侧毫米数',y='距上侧毫米数')
    if path=='web.guide.show':
        hints = dict(HINTS,target='当前扫描返回的有效编号')
    if path=='office.sheet.xlsx.copy-range':
        hints = dict(HINTS,target='已有目标表名')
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
    if path=='office.session' and active:
        status = 'terminal_required'
    elif path.startswith('assistant.chrome.'):
        status = 'check_installation' if find_spec('PySide6') else 'missing_dependency'
        if active and path not in ('assistant.chrome.open','assistant.chrome.tabs','assistant.chrome.current','assistant.chrome.select','assistant.chrome.scroll','assistant.chrome.drafts','assistant.chrome.compose'):
            status = 'terminal_required'
    elif spec.mode == 'session' and not active:
        status = 'session_required'
    elif spec.dependency in ('pptx','PIL','openpyxl','docx') and not find_spec(spec.dependency):
        status = 'missing_dependency'
    elif path=='office.sheet.xlsx.pivot' and not (
            Path(os.environ.get('ProgramFiles','C:/Program Files'))/'LibreOffice/program/python.exe').is_file():
        status = 'missing_dependency'
    elif (spec.dependency == 'LibreOffice' or path=='office.sheet.xlsx.formula') and not (
            Path(os.environ.get('ProgramFiles','C:/Program Files'))/'LibreOffice/program/soffice.com').is_file():
        status = 'check_installation'
    result = dict(name=path.split('.')[-1], title=spec.title, type='command', status=status)
    if not brief:
        result.update(path=path, requires='openpyxl + LibreOffice' if path in ('office.sheet.xlsx.formula','office.sheet.xlsx.pivot') else spec.dependency or ('xy session，使用当前窗口' if spec.mode=='session' else '本机'),
                      options={'--'+o.rstrip('?').replace('_','-'):
                               dict(required=not o.endswith('?'), hint=hints[o.rstrip('?')]) for o in spec.options},
                      check=spec.check, output='JSON；会话操作可能需要在窗口确认并等待反馈')
    if not brief and '.native.' in path:
        result['requires']='已安装的指定套件及 COM 或 UNO，PPT 另需 python-pptx'
        if path.endswith('.write'):
            result['options']['--values']['hint']='二维 JSON 数组，大小与区域一致'
    return result
