"""Explicit single-edit Office commands. Files are supplied separately."""
import re
from pathlib import Path


def plan(text):
    t = re.sub(r'^(?:请)?(?:帮我)?(?:把|将)?','',text.strip().removesuffix('。'))
    if t in ('冻结首行','冻结第一行','固定首行'):
        return ['office','sheet','xlsx','freeze']
    m = re.fullmatch(r'第([1-9]\d{0,3})段(加粗|居中|左对齐|右对齐|双倍行距|设为[一二三四五六七八九]级标题)',t)
    if m:
        action = m[2]
        edits = {'加粗':['style','--bold','yes'],'双倍行距':['spacing','--spacing','2']}
        for label,align in [('居中','center'),('左对齐','left'),('右对齐','right')]:
            edits[label] = ['paragraph','--align',align]
        if action.startswith('设为'):
            edits[action] = ['heading','--level',str(1+'一二三四五六七八九'.index(action[2]))]
        return ['office','doc','docx',*edits[action],'--index',m[1]]
    m = re.fullmatch(r'第([1-9]\d{0,3})页移到第([1-9]\d{0,3})页',t)
    if m and m[1]!=m[2]:
        return ['office','ppt','layout','reorder','--slide',m[1],'--index',m[2]]


def run(edit,options):
    from xy import request
    flags = ['--root','--src','--dst']+(['--sheet'] if edit[1]=='sheet' else [])
    if (len(options)!=2*len(flags) or sorted(options[::2])!=sorted(flags)
            or any(not v.strip() or v.startswith('-') for v in options[1::2])):
        return dict(status='blocked',reason='explicit_file_required',required=flags)
    return dict(request(edit+options),path='.'.join(edit[:4]))


def choose(parent,edit,text,allowed):
    from PySide6.QtWidgets import QFileDialog,QInputDialog,QMessageBox
    ext = {'sheet':'xlsx','doc':'docx','ppt':'pptx'}[edit[1]]
    name,_ = QFileDialog.getOpenFileName(parent,'选择待处理的文件，原件不变','',f'*.{ext}')
    if not name or not allowed():
        return
    src = Path(name)
    dst = src.with_name(src.stem+'-弦音副本'+src.suffix)
    if dst.exists():
        return '同名副本已存在，未覆盖。'
    args = ['--root',str(src.parent),'--src',src.name,'--dst',dst.name]
    sheet = ''
    if edit[1]=='sheet':
        sheet,ok = QInputDialog.getText(parent,'指定工作表','请输入完整工作表名')
        if not ok or not sheet.strip() or not allowed():
            return
        args += ['--sheet',sheet]
    question = f'{text} {sheet}\n原件 {src}\n创建并核对副本 {dst}\n仅支持普通文档，复杂格式可能变化。'
    box = QMessageBox(parent)
    from PySide6.QtCore import Qt
    box.setTextFormat(Qt.PlainText)
    box.setText(question)
    box.setStandardButtons(QMessageBox.Yes|QMessageBox.No)
    box.setDefaultButton(QMessageBox.No)
    if box.exec()!=QMessageBox.Yes or not allowed():
        return
    result = run(edit,args)
    if result['status']=='verified':
        return '副本已核对。'+str(dst)
    return '未能核实副本。'+str(result.get('detail',result['status']))
