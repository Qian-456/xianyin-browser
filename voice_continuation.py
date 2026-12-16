"""Brief, call-local continuations of explicitly unfinished public searches."""
import re
import time
from public_queries import PRIVATE, PINNED


def terms(text):
    # User-supplied event vocabulary. Never rewrite URLs, names in files or free dictation.
    return text.replace('黑克松','黑客松')


def plain(value):
    return value.strip(' ，,。？！?!、')


class SearchContinuation:
    def __init__(self):
        self.pending = ''
        self.until = 0

    def feed(self,words):
        text = plain(words)
        pending,self.pending = self.pending,''
        if PRIVATE.search(text) or PINNED.search(text) or re.search(
                r'取消|停下|算了|暂停|别搜|不要|挂断|不用|再见|结束|就这样|先这样|打开|关闭|运行|执行|保存|写入|发送|修改|文件|账号|联系方式|地址|姓名',text):
            return '',False
        if re.search(r'https?|\.[a-zA-Z]{2,}',text):
            return '',False
        match = re.fullmatch(r'(?:请|帮我|麻烦|你|给我)*(?:搜索一下|搜索|搜一下|搜|查一下|查询)\s*'
                             r'([\w +.-]{1,48}?)[，, ]*(?:要那种|我要那种|就是那种|那种|要的是|就是|要那种就是|要那种\s*就是)',text)
        if match:
            self.pending=match[1].strip()
            self.until=time.monotonic()+12
            return '',True
        if not pending or time.monotonic()>self.until:
            return '',False
        word=re.sub(r'^(?:就是|我说的是|我说|那种|要的是|是)[，, ]*','',text)
        if (not re.fullmatch(r'[\w +.-]{2,24}',word) or re.search(
                r'搜|查|不对|帮我|请|什么|怎么|好嘞|好的|好了|好吧|赶紧|结束|没了|没事|不用|没关系|等会|再说|同意|知道了|明白|没问题|嗯|谢谢|等一下|等等|继续|再说|可以|确认|没错|换个|算啦|别了|停|取消|再见|行了|拜拜|^好+$|^行+$',word)
                or re.search(r'\d{5}|https?|\.[a-zA-Z]{2,}',word)):
            return '',False
        joiner = '' if re.fullmatch(r'[\u4e00-\u9fff]+',word+pending) else ' '
        return terms(word if pending in word else word+joiner+pending),False
