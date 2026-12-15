"""Small Chinese grammar for WPS Writer. Never execute instructions inside quotes."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Plan:
    launch: bool = False
    create: bool = False
    text: str = ''
    append: bool = False
    save: str = ''
    desktop: bool = False
    question: str = ''
    home: bool = False


APP = r'(?:w\s*p\s*s|ｗｐｓ)(?:\s*office)?(?:\s*文字)?'
OPEN = re.compile(rf'(?:(?:打开|启动|运行|用|使用|在|进入)\s*(?:桌面上?的?)?{APP}(?:\s*(?:里面|里|中))?|把\s*{APP}\s*打开)(?![a-z0-9.])',re.I)
NEW = re.compile(r'(?:新建|创建|建|新开)(?:一?[个份篇张])?(?:空白|新的?)?(?:文字|Word|WPS(?:文字)?)?(?:文档|文稿)',re.I)
WRITE = re.compile(r'(?:在(?:里面|文档中|文档里|末尾))?(?:帮我)?(继续写(?:入|上)?|接着写(?:入|上)?|再写(?:一[行段句]|入|上)?|写一[行段句](?:话)?|追加(?:一[行段句])?|另起一行(?:写入|写上|写)?|写入|输入|写上|打上|内容(?:是|为))')
SAVE = re.compile(r'(?:把(?:它|文档))?(?:另存|保存)(?:(?:在|到)(?:电脑)?(桌面))?(?:[，, ]*(?:文件名(?:叫|为)?|命名为|名字叫|为|成)\s*(.{1,100}?))?(?:(?:，?保存)?到(桌面))?')
JOIN = re.compile(r'[\s，,、。；;]*(?:(?:然后|接着(?!写)|并且|并|再(?!写)|最后|之后|后|帮我|给我|请)[\s，,]*)*')
QUOTES = {'“':'”','"':'"','「':'」','‘':'’'}
HINT = '这一步还不明确，未执行。可以说「打开 WPS，新建一个文档，写入“会议纪要”」。'


def tail(s):
    return JOIN.sub('',s,count=1)


def parse(text, active=False):
    raw = re.sub(r'^(?:桌面\s+)?(?:请你?|麻烦你?)?\s*(?:帮我|给我|替我)?\s*(?:先)?\s*','',text.strip())
    op = OPEN.match(raw)
    if not op and not active:
        first = NEW.match(raw)
        if not first or 'wps' not in first[0].casefold():
            return None
    rest = tail(raw[op.end():] if op else raw)
    if op and not rest.strip('！!'):
        return Plan(launch=True,home='文字' not in op[0])
    new = NEW.match(rest)
    if new:
        rest = tail(rest[new.end():])
    write = WRITE.match(rest)
    value = ''
    append = False
    if write:
        append = write[1].startswith(('追','继续','接着','另起','再'))
        rest = rest[write.end():].lstrip(' ：:')
        if rest[:1] in QUOTES:
            end = rest.find(QUOTES[rest[0]],1)
            if end < 0:
                return Plan(question='正文引号没有闭合，未执行。')
            value, rest = rest[1:end],tail(rest[end+1:])
        else:
            parts = re.split(r'[，,；;]\s*(?=(?:然后|再|最后|并)?(?:保存|另存))',rest,maxsplit=1)
            value, rest = parts[0],tail(parts[1]) if len(parts)>1 else ''
        if not value.strip() or len(value)>32000 or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]',value):
            return Plan(question='请提供 1 到 32000 字的正文，例如「写入“会议纪要”」。')
    rest = rest.strip(' 。！!')
    save = SAVE.fullmatch(rest)
    if not (op or new or write or save):
        return None
    if rest and not save:
        return Plan(question=HINT)
    name = ''
    if save:
        name = (save[2] or '弦音文稿').strip(' “”"「」')
        name = re.sub(r'\.docx$','',name,flags=re.I)
        if (not re.fullmatch(r'[\w \-（）()·]{1,80}',name) or name.endswith(' ') or
                re.fullmatch(r'CON|PRN|AUX|NUL|COM\d|LPT\d',name,re.I)):
            return Plan(question='请给文档取一个简单的文件名，例如「保存到桌面，命名为周报」。')
    return Plan(bool(op),bool(new or (op and write and not append)),value,append,name,
                bool(save and (save[1] or save[3])))
