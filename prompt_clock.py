"""Local wall time for product prompts. No network or background timer."""
from datetime import datetime


def local_time():
    return datetime.now().astimezone()


def clock_hint(now):
    offset = now.strftime('%z')
    day = '一二三四五六日'[now.weekday()]
    return f'\n本机今天 {now:%Y-%m-%d} 星期{day} UTC{offset[:3]}:{offset[3:]}。相对日期以此为准。'
