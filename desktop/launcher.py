"""Local open requests, scoped to desktop entries or fixed application paths."""
import os
from pathlib import Path
import re
import subprocess
from PySide6.QtCore import QStandardPaths

ALIASES = {'记事本':'notepad','notepad':'notepad','shotcut':'shotcut',
           'writer':'writer','calc':'calc','impress':'impress',
           'libreoffice':'libreoffice','计算器':'calc.exe'}
TYPES = set('.txt .md .pdf .odt .ods .odp .doc .docx .xlsx .xls .csv .ppt .pptx .png .jpeg .jpg .webp .gif .wav .mp3 .mp4 .mkv .avi .mov .mlt .lnk'.split())


def command(text):
    text=text.strip()
    m=re.fullmatch(r'(?:请)?(?:帮我)?打开\s*(?:电脑)?桌面(?:上)?(?:的)?\s*(.*)',text)
    if m:
        return '打开 '+(m[1].strip() or '桌面')
    m=re.fullmatch(r'(?:请)?(?:帮我)?(?:打开|启动|运行)\s*(.+)',text)
    if m:
        from .app_launch import shortcut
        name=m[1].strip(' 。！!')
        if name.casefold() in ALIASES or shortcut(name,desktop_dirs()):
            return '打开 '+name
    if text.startswith('桌面'):
        return text[2:].strip()
    return None


def desktop_dirs():
    roots = [Path(p) for p in QStandardPaths.standardLocations(QStandardPaths.DesktopLocation) if p]
    if os.getenv('PUBLIC'):
        roots.append(Path(os.environ['PUBLIC'])/'Desktop')
    return list(dict.fromkeys(p for p in roots if p.is_dir()))


def matches(query,roots):
    query=query.strip().strip('“”"').casefold()
    if not query or any(c in query for c in '/\\:*?<>|') or query in ('.','..'):
        return []
    if query=='桌面':
        return roots[:1]
    exact,partial=[],[]
    for folder in roots:
        for p in folder.iterdir():
            if p.is_symlink() or p.is_junction() or p.name.startswith(('.','~$')):
                continue
            if not p.is_dir() and (p.suffix.lower() not in TYPES or not p.is_file()):
                continue
            name=p.name.casefold()
            if query in (name,p.stem.casefold()):
                exact.append(p)
            elif query in name:
                partial.append(p)
    return sorted(exact or partial,key=lambda p:p.name.casefold())


def app_args(name):
    app=ALIASES.get(name.casefold())
    if not app:
        return None
    if app in ('notepad','calc.exe'):
        return [str(Path(os.environ['SystemRoot'])/'System32'/('notepad.exe' if app=='notepad' else app))]
    programs=Path(os.environ['ProgramFiles'])
    if app=='shotcut':
        local=Path(os.environ['LOCALAPPDATA'])/'Programs/Shotcut/shotcut.exe'
        return [str(local if local.is_file() else programs/'Shotcut/shotcut.exe')]
    return [str(programs/'LibreOffice/program/soffice.exe')]+([] if app=='libreoffice' else ['--'+app])


def open_local(query, parent, spoken, confirm):
    from PySide6.QtWidgets import QFileDialog, QInputDialog
    args=app_args(query)
    if args:
        if spoken and not confirm('启动应用 '+query+'？'):
            return '已取消。'
        subprocess.Popen(args)
        return '已请求启动 '+query
    if not query and not spoken:
        path,_=QFileDialog.getOpenFileName(parent,'打开本地内容',str(desktop_dirs()[0]) if desktop_dirs() else '',
            '常用文档与媒体 ('+' '.join('*'+s for s in sorted(TYPES))+')')
        if not path:
            return '已取消。'
        item=Path(path)
    else:
        choices=matches(query,desktop_dirs())
        if not choices:
            return '未找到匹配项。可以输入「桌面 打开」手动选择文档。'
        item=choices[0]
        if len(choices)>1:
            selected,ok=QInputDialog.getItem(parent,'打开桌面内容','请选择一项',[str(p) for p in choices],0,False)
            if not ok:
                return '已取消。'
            item=Path(selected)
    if item.is_symlink() or item.is_junction() or not (item.is_dir() or item.is_file() and item.suffix.lower() in TYPES):
        return '不支持这个项目。'
    if spoken or item.suffix.lower()=='.lnk' or query and query.casefold() not in ('桌面',item.name.casefold(),item.stem.casefold()):
        if not confirm('请确认要打开的项目。快捷方式可能会启动程序。\n'+str(item)):
            return '已取消。'
    os.startfile(str(item))
    return '已请求系统打开 '+item.name
