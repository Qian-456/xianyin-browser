"""In-process capability lookup, without Qt, network or action dispatch."""
from functools import lru_cache
import re
from unicodedata import normalize
from xy_catalog import COMMANDS, GROUPS, describe


ALIASES = {
    'assistant.chrome.talk':'语音搜索 语音网页操作',
    'assistant.chrome.search':'必应搜索 搜索网页',
    'assistant.chrome.links':'列出链接 搜索结果',
    'assistant.chrome.find':'页内查找',
    'assistant.chrome.fill':'填写输入框',
    'assistant.chrome.current':'当前标签 当前页面',
    'assistant.chrome.read':'读取当前页 页面正文',
    'assistant.chrome.select':'切换标签',
    'assistant.chrome.open':'打开邮箱 打开Gmail 谷歌邮箱',
    'assistant.chrome.voice':'写邮件 起草邮件 语音邮件',
    'office.sheet.xlsx.pivot':'数据透视表 分组求和 透视分析',
    'office.sheet.xlsx.chart':'生成图表 折线图 柱状图',
    'office.sheet.xlsx.copy-range':'跨表复制 复制区域 复制数据',
    'office.ppt.layout.textbox':'添加文本框 插入文字框',
    'office.ppt.layout.notes':'演讲者备注 幻灯片备注',
    'office.doc.docx.table':'插入表格 文档表格',
    'office.doc.docx.list-items':'编号列表 项目符号',
    'office.sheet.xlsx.formula':'公式重算 填充公式 自动求和 计算总计',
    'office.sheet.xlsx.range':'读取区域 查看表格', 'office.sheet.xlsx.fill':'批量填表 写入区域',
    'office.sheet.xlsx.style':'单元格背景色 区域填色',
    'office.doc.docx.spacing':'双倍行距 调整行间距', 'office.doc.docx.style':'正文加粗 文字颜色',
    'office.ppt.layout.background':'幻灯片背景色 PPT背景颜色',
    'office.ppt.layout.style':'幻灯片标题颜色 PPT字号',
    'office.ppt.layout.reorder':'移动幻灯片 调整幻灯片顺序',
    'file.find':'查找文件 搜索文件 找文件 按大小 按日期 最近修改 最大文件 文件排序',
    'file.rename':'重命名 改文件名', 'file.batch':'批量重命名 批量改名 加前缀',
    'file.undo':'撤销改名 撤回重命名 撤回批量改名', 'file.zip.pack':'打包 压缩文件',
    'office.sheet.xlsx.freeze':'冻结第一行 固定首行 锁定表头 冻结表头',
    'office.sheet.xlsx.write':'修改单元格 填表 写单元格',
    'office.sheet.xlsx.sort':'升序 降序 排序', 'office.sheet.xlsx.filter':'筛选 过滤',
    'office.doc.docx.heading':'一级标题 标题样式', 'office.doc.docx.font':'换字体 字号 黑体',
    'office.doc.docx.paragraph':'段落居中 左对齐 右对齐',
    'office.ppt.image.insert':'插图 添加图片 放图片', 'office.ppt.image.align':'图片居中 图片对齐',
    'office.ppt.image.resize':'缩放图片 调整图片大小', 'office.ppt.image.move':'移动图片',
    'office.export.pdf':'转PDF 导出PDF 另存PDF',
    'desktop.guide.circle':'画圈 圈出来 圈出按钮 圈一下 圈住',
    'desktop.guide.arrow':'画箭头 指一下 指给我看', 'desktop.guide.highlight':'高亮 标记位置',
    'desktop.guide.clear':'清除标记 取消高亮 去掉箭头',
    'web.element.locate':'找按钮 定位按钮位置 按钮在哪里 定位按钮 获取坐标',
    'web.element.click':'点击按钮 点一下', 'web.search.results':'搜索结果 搜索列表',
    'web.page.find':'页内搜索 网页查找 找关键词 查找关键词 搜索关键词 页内查找',
    'web.page.query':'网页搜索 搜网页 上网搜', 'web.page.extract':'读取正文 提取网页正文 提取文字',
    'web.page.wait':'等待文字 等待加载', 'web.page.verify':'检查文字 核对文字'
}


def clean(s):
    return re.sub(r'[^\w]|_', '', normalize('NFKC',s).casefold())


def grams(s):
    return set(zip(s,s[1:]))


@lru_cache(maxsize=1)
def index():
    rows = []
    for path,spec in COMMANDS.items():
        parts = path.split('.')
        groups = ' '.join(GROUPS['.'.join(parts[:i])] for i in range(1,len(parts)))
        names = [clean(n) for n in [path,parts[-1],spec.title,*ALIASES.get(path,'').split()]]
        context = clean(groups)
        rows.append((path,names,context,grams(context).union(*(grams(n) for n in names))))
    return rows


def search(args, active=False):
    if args == ['--help']:
        return dict(usage='xy search 关键词 [--limit 1-20]，只查本地能力，不执行动作')
    limit = 5
    if len(args)>=2 and args[-2]=='--limit':
        limit,args = int(args[-1]),args[:-2]
    q = clean(''.join(args))
    if not 1<=limit<=20 or not 1<=len(q)<=128:
        raise ValueError('需要关键词（1–128 字），limit 1–20')
    intent = re.sub(r'帮我|请问|一下|我要|我想', '', q)
    intent = re.sub(r'(找|定位|圈出|点击)(.{1,12})按钮',r'\1按钮',intent)
    if intent.startswith(('撤销','撤回','取消改名','还原文件名')) and any(
            word in intent for word in ('改名','重命名','前缀','文件名')):
        intent = '撤销改名'
    pairs = grams(q)
    ranked = []
    for path,names,context,features in index():
        overlap = len(pairs & features)
        match = max((len(n) for n in names if n in q and len(n)>1),default=0)
        direct = any(q in n for n in names)
        intent_match = intent in names
        if not (direct or intent_match or q in context or match or overlap>=max(1,len(pairs)*0.35)):
            continue
        score = (1000*(q==names[0])+100*(q in names)+150*intent_match+20*direct+10*(q in context)
                 +5*match+4*overlap)
        ranked.append((-score,path))
    items = []
    for _,path in sorted(ranked)[:limit]:
        info = describe(path,active)
        opts = [name+('' if opt['required'] else '?') for name,opt in info['options'].items()]
        items.append(dict(path=path,title=info['title'],status=info['status'],mode=COMMANDS[path].mode,
                          options=opts,help='xy '+path.replace('.',' ')+' --help'))
    return dict(status='ok',items=items,total=len(ranked))
