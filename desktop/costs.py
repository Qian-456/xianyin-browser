"""Local desktop telemetry. No free-form user strings, control names, paths or outputs."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime,timezone
from functools import wraps
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

current = ContextVar('desktop_operation',default=None)


class Operation:
    def __init__(self,path,app,action,feature='',*,start=None,group='interactive',version=''):
        self.path = Path(path)
        self.start = start or perf_counter()
        self.queued = self.closed = False
        self.row = dict(id=uuid4().hex,at=datetime.now(timezone.utc).isoformat(),app=app,
                        action=action,feature=feature,group=group,version=version,
                        result='unverified',steps=[],retries=0,model_calls=0,
                        input_tokens=0,output_tokens=0,model_api_usd=0,
                        local_compute_usd=None)

    @contextmanager
    def bind(self):
        token = current.set(self)
        try:
            yield self
        finally:
            current.reset(token)

    def finish(self,result=None):
        if self.closed:
            return True
        self.closed = True
        if result:
            self.row['result'] = result
        self.row.update(elapsed_ms=round((perf_counter()-self.start)*1000,2),
                        tool_calls=sum(s['tool'] for s in self.row['steps']))
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with self.path.open('a',encoding='utf8') as out:
                out.write(json.dumps(self.row,ensure_ascii=False,separators=(',',':'))+'\n')
            return True
        except OSError:
            return False


def status(code):
    op = current.get()
    if op:
        op.row['result'] = code


@contextmanager
def step(name,tool=True):
    op = current.get()
    if not op:
        yield
        return
    t = perf_counter()
    item = dict(name=name,offset_ms=round((t-op.start)*1000,2),tool=bool(tool),result='returned')
    op.row['steps'].append(item)
    try:
        yield
    except Exception:
        item['result'] = 'error'
        raise
    finally:
        item['ms'] = round((perf_counter()-t)*1000,2)


def timed(name):
    def wrap(fn):
        @wraps(fn)
        def measure(*args,**kwargs):
            with step(name):
                return fn(*args,**kwargs)
        return measure
    return wrap


def identify(cmd):
    from .tab_close import CloseTab
    if isinstance(cmd,CloseTab):
        return cmd.app,'关闭标签页',''
    from .features import Request,app_name
    from .wps_intent import Plan
    if isinstance(cmd,Request):
        return cmd.app,cmd.action,cmd.feature
    if isinstance(cmd,Plan):
        ops = [key for key,value in [('打开',cmd.launch),('新建',cmd.create),
            ('追加' if cmd.append else '写入',cmd.text),('保存',cmd.save)] if value]
        return 'WPS','+'.join(ops) or '确认','首页' if cmd.home else '文字'
    words = cmd.split()
    verb = words[0] if words else ''
    if verb=='打开':
        return app_name(cmd[2:].strip()) or '本地项目','打开',''
    allowed = '窗口 控件 预览 读取 绑定 文件 快速输入 后台 纯视觉 学习 混合 汇总 拼接 打包 验包 笔记清单 媒体检查 副本 技能 清除技能'.split()
    return '桌面',verb if verb in allowed else '其他',''


def recent(path):
    from collections import deque
    if not path.exists():
        return '还没有本机操作记录。'
    lines = []
    with path.open(encoding='utf8') as f:
        for raw in deque(f,maxlen=8):
            try:
                r = json.loads(raw)
                lines.append(f"{r['app']} {r['action']}{r['feature']} · {r['elapsed_ms']:.0f} ms · "
                             f"{r['tool_calls']} 次工具调用 · {r['result']}")
            except (ValueError,KeyError):
                continue
    return '最近的本地操作 · 模型费用 0 美元，不含设备成本\n'+'\n'.join(reversed(lines))
