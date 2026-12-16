"""Experimental Windows terminal voice lane. No embedded browser or send tool."""
import json
import os
import subprocess
import sys
import time
from urllib.parse import urlencode

from chrome_path import executable

HOME = 'https://mail.google.com/'
FIELDS = ('recipient', 'subject', 'body')


def launch(url):
    chrome = executable('Chrome')
    if not chrome:
        return dict(status='blocked', reason='chrome_missing')
    try:
        subprocess.Popen([chrome, url])
    except OSError:
        return dict(status='error', reason='chrome_launch_failed')
    return dict(status='requested', browser='Chrome', verified=False)


def open_mail(target):
    if target.strip().casefold() not in ('邮箱','gmail','谷歌邮箱','打开邮箱'):
        return dict(status='invalid_arguments')
    return launch(HOME)


def valid_draft(args):
    if not isinstance(args,dict) or set(args)!=set(FIELDS):
        return False
    for k,limit in zip(FIELDS,(80,180,1600)):
        value = args[k]
        if not isinstance(value,str) or not value.strip() or len(value)>limit:
            return False
        if any(not c.isprintable() and (k!='body' or c!='\n') for c in value):
            return False
    return True


def compose(args,confirmation):
    if not valid_draft(args):
        return dict(status='invalid_arguments')
    if confirmation!='DRAFT':
        return dict(status='cancelled')
    query = urlencode({'view':'cm','fs':'1','su':args['subject'],'body':args['body']})
    return launch(HOME+'mail/?'+query)


def config():
    def tool(name,description,keys):
        return dict(type='function',function=dict(name=name,description=description,
            parameters=dict(type='object',properties={k:dict(type='string') for k in keys},
                            required=list(keys),additionalProperties=False)))
    return dict(modalities=['text'],turn_detection=None,
        instructions=('你是弦音的语音邮件助手。只有用户明确要求打开邮箱或写邮件时才调用工具。'
          '未指定服务的邮箱默认是 Gmail。若指定其他服务、询问邮件内容或只聊天，不调用工具。'
          '先调用 open_mail。用户仅需打开时到此停止。若要求起草，收到 opening 后调用 draft_preview。'
          '收件人只写用户说的称呼，未知写待确认。写简短主题和完整的中文正文，不编造事实、地址或署名。'
          '不发送、不读信、不声称登录。'),
        tools=[tool('open_mail','在 Chrome 打开 Gmail 邮箱',()),
               tool('draft_preview','本地预览草稿，不能发送',FIELDS)])


def prompt(message):
    print(message,file=sys.stderr,flush=True)
    return input()


def note(message):
    print(message,file=sys.stderr,flush=True)


class Turn:
    def __init__(self, activate=None):
        self.activate = activate
        self.seen = set()
        self.opened = False
        self.draft = None
        self.usage = []
        self.action_ms = None
        self.submitted = None

    def process(self,response,send):
        if response.get('usage'):
            self.usage.append(response['usage'])
        if response.get('status')!='completed':
            return 'incomplete'
        calls = [i for i in response.get('output',[]) if i.get('type')=='function_call']
        if not calls:
            return 'opened' if self.opened else 'no_call'
        if len(calls)!=1:
            return 'unexpected'
        item = calls[0]
        cid = item.get('call_id')
        if not isinstance(cid,str) or not cid or cid in self.seen:
            return 'duplicate_or_missing_id'
        self.seen.add(cid)
        try:
            args = json.loads(item['arguments'])
        except (KeyError,ValueError,TypeError):
            return 'invalid_arguments'
        if not self.opened and item.get('name')=='open_mail' and args=={}:
            self.action_ms = round((time.monotonic()-self.submitted)*1000,2)
            if self.activate:
                self.activate()
            elif open_mail('邮箱')['status']!='requested':
                return 'chrome_failed'
            self.opened = True
            send('conversation.item.create',item=dict(type='function_call_output',call_id=cid,
                 output=json.dumps(dict(status='opening'))))
            send('response.create')
            return None
        if self.opened and item.get('name')=='draft_preview' and valid_draft(args):
            self.draft = args
            return 'preview'
        return 'unexpected'


def run_turn(capture, *, timeout=42, activate=None, lane=None):
    """capture(send, pump) must explicitly complete before a response can execute."""
    from PySide6.QtCore import QCoreApplication, QSettings, QUrl
    from PySide6.QtNetwork import QNetworkProxy, QNetworkRequest
    from PySide6.QtWebSockets import QWebSocket
    from planning_model import api_key
    from qwen_live import endpoint
    app = QCoreApplication.instance() or QCoreApplication([])
    settings = QSettings('BrowserAssistantDemo','Voice')
    key = api_key('',settings.value('dashscopeConfig',''))
    if not key:
        return 'missing_key',lane or Turn()
    workspace = settings.value('workspace',os.getenv('DASHSCOPE_WORKSPACE_ID',''))
    ws = QWebSocket()
    if settings.value('qwenDirect',False,type=bool):
        ws.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
    ws.setMaxAllowedIncomingMessageSize(4*1024*1024)
    req = QNetworkRequest(QUrl(endpoint(workspace)))
    req.setRawHeader(b'Authorization',('Bearer '+key).encode('ascii'))
    turn = lane or Turn(activate)
    deadline = time.monotonic()+timeout
    events = []
    ws.textMessageReceived.connect(events.append)
    ws.disconnected.connect(lambda:events.append('{"type":"error"}'))

    def pump():
        app.processEvents()
        if time.monotonic()>deadline or ws.bytesToWrite()>128000:
            raise TimeoutError
        if events and started and turn.submitted is None:
            # A disconnected or rejected stream must stop capturing immediately.
            if any(json.loads(item).get('type')=='error' for item in events):
                raise RuntimeError
        if len(events)>512:
            raise ValueError
        time.sleep(.004)

    def send(kind,**fields):
        ws.sendTextMessage(json.dumps(dict(type=kind,**fields),ensure_ascii=False))

    if lane is not None:
        def poll():
            pump()
            if capture is microphone and cancel_pressed():
                raise KeyboardInterrupt
        lane.poll = poll
    try:
        ws.open(req)
        started = False
        while True:
            pump()
            if capture is microphone and cancel_pressed():
                return 'cancelled',turn
            if not events:
                continue
            e = json.loads(events.pop(0))
            t = e['type']
            if lane is not None:
                lane.event(e)
                if t=='conversation.item.input_audio_transcription.completed' and turn.submitted is not None:
                    status = lane.quick_result(e)
                    if status:
                        return status,turn
            if t=='error':
                return 'connection_or_service_error',turn
            if t=='session.created':
                send('session.update',session=lane.config() if lane is not None else config())
            elif t=='session.updated' and not started:
                started = True
                if not capture(send,pump):
                    return 'cancelled',turn
                turn.submitted = time.monotonic()
                send('input_audio_buffer.commit')
                send('response.create')
            elif t=='response.done' and turn.submitted is not None:
                status = turn.process(e['response'],send)
                if status:
                    return status,turn
    except TimeoutError:
        return 'timeout',turn
    except (ValueError,KeyError,TypeError,RuntimeError,OSError):
        return 'transport_error',turn
    finally:
        ws.abort()


def cancel_pressed():
    import msvcrt
    return msvcrt.kbhit() and msvcrt.getwch()=='\x1b'


def microphone(send,pump):
    import base64
    import msvcrt
    from PySide6.QtMultimedia import QAudioSource, QMediaDevices
    from qwen_live import fmt
    inp = QMediaDevices.defaultAudioInput()
    if inp.isNull() or not inp.isFormatSupported(fmt(16000)):
        raise RuntimeError
    mic = QAudioSource(inp,fmt(16000))
    reader = mic.start()
    if reader is None:
        raise RuntimeError
    note('正在录音。说完按回车，Esc 取消，最长 15 秒。')
    data = bytearray()
    start = time.monotonic()
    try:
        while time.monotonic()-start<15:
            pump()
            data.extend(bytes(reader.readAll()))
            while len(data)>=1280:
                send('input_audio_buffer.append',audio=base64.b64encode(data[:1280]).decode())
                del data[:1280]
            if msvcrt.kbhit():
                key = msvcrt.getwch()
                if key=='\x1b':
                    return False
                if key=='\r':
                    if data:
                        send('input_audio_buffer.append',audio=base64.b64encode(data).decode())
                    return True
        return False
    finally:
        mic.stop()
        note('已停止录音。')


def voice(window=None):
    if not sys.stdin or not sys.stdin.isatty() or not sys.stderr.isatty():
        return dict(status='blocked',reason='interactive_terminal_required')
    if not executable('Chrome'):
        return dict(status='blocked',reason='chrome_missing')
    try:
        if prompt('按回车允许本轮录音实时发送至千问并按语音请求打开 Gmail，其他输入取消。等待录音提示。'):
            return dict(status='cancelled')
        activate = None
        if window is not None:
            from xy_tabs import selected_window, identity, ensure_target, workflow
            win = selected_window(window)
            expected = identity(win)
            def activate():
                ensure_target(win,expected)
                if win.is_minimized():
                    win.restore()
        status,turn = run_turn(microphone,activate=activate)
        if status=='cancelled':
            return dict(status='cancelled',opened=turn.opened)
        if status=='opened':
            return dict(status='requested',verified=False,action_ms=turn.action_ms)
        if status!='preview':
            return dict(status='blocked',reason=status,opened=turn.opened)
        d = turn.draft
        note('收件人称呼（不填入地址） '+d['recipient']+'\n主题 '+d['subject']+'\n'+d['body'])
        if window is not None:
            ensure_target(win,expected)
            approval = prompt('核对当前 Gmail 账号和预览。输入 DRAFT 写入空收件人草稿并重开检查，其他输入取消。不会发送。')
            if approval!='DRAFT':
                return dict(status='cancelled')
            return workflow(win,expected,d,approval)
        approval = prompt('核对 Chrome 当前账号。主题和正文将进入 URL 与浏览历史，只适合非敏感内容。输入 DRAFT 打开 Gmail 写信页，其他输入取消。不会发送。')
        return dict(compose(d,approval),action_ms=turn.action_ms)
    except (KeyboardInterrupt,EOFError):
        return dict(status='cancelled')
