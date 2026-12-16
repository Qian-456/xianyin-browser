"""Read Chrome via Windows UI Automation. No debug port, profile or clipboard access."""
import re
import time
from pathlib import Path
from urllib.parse import urlsplit


class Blocked(Exception):
    pass


def one(items, reason):
    if len(items)!=1:
        raise Blocked(reason)
    return items[0]


def windows():
    import win32api
    import win32process
    from pywinauto import Desktop
    for win in Desktop(backend='uia').windows(class_name='Chrome_WidgetWin_1'):
        try:
            proc = win32api.OpenProcess(0x1000,False,win.process_id())
            if Path(win32process.GetModuleFileNameEx(proc,0)).name.lower()=='chrome.exe':
                yield win
        except OSError:
            continue


def tabs(win):
    return [t for t in win.descendants(control_type='TabItem')
            if t.element_info.class_name=='Tab']


def document(win):
    return one([d for d in win.descendants(control_type='Document')
                if d.parent().element_info.control_type!='Document'],'ambiguous_document')


def info(win):
    active = one([t for t in tabs(win) if t.is_selected()],'ambiguous_tab')
    doc = document(win)
    url = urlsplit(doc.iface_value.CurrentValue)
    return dict(window=win.handle,title=active.window_text(),host=url.hostname,
                page_title=doc.window_text())


def gmail(win):
    doc = document(win)
    url = urlsplit(doc.iface_value.CurrentValue)
    if url.scheme!='https' or url.netloc!='mail.google.com' or not re.fullmatch(r'/mail/u/\d+/',url.path):
        raise Blocked('select_gmail')
    return doc


def find(doc,kind,names):
    return [el for el in doc.descendants(control_type=kind) if el.window_text() in names]


SUBJECT = ('主题','Subject')


def begin(win):
    doc = gmail(win)
    if doc.descendants(control_type='Window') or find(doc,'Edit',SUBJECT):
        raise Blocked('editor_already_open')
    button = one(find(doc,'Button',('写邮件','Compose')),'compose_not_unique')
    button.iface_invoke.Invoke()
    return dict(status='requested',action='blank_editor')


def fields(win):
    dlg = one(gmail(win).descendants(control_type='Window'),'require_one_editor')
    subj = one([el for el in dlg.descendants(control_type='Edit')
                if 'aoT' in el.element_info.class_name.split()],'missing_subject')
    body = one([el for el in dlg.descendants(control_type='Edit')
                if 'editable' in el.element_info.class_name.split()],'missing_body')
    recipients = dlg.descendants(control_type='ComboBox')
    if recipients:
        to = one(recipients,'check_recipient')
        if to.window_text() not in ('发送至收件人','To recipients','To') or to.iface_value.CurrentValue.strip():
            raise Blocked('recipient_present')
        if dlg.descendants(control_type='ListItem'):
            raise Blocked('check_recipient')
    elif not find(dlg,'Text',('收件人','Recipients')):
        raise Blocked('check_recipient')
    return dlg,subj,body


def value(el):
    return el.iface_value.CurrentValue.replace('\r\n','\n').rstrip('\n')


def check(win,expect):
    dlg,subj,body = fields(win)
    return dict(subject=value(subj)==expect['subject'],body=value(body)==expect['body'],
                empty_to_input=True)


def write_blank(win,expect):
    dlg,subj,body = fields(win)
    if value(subj) or value(body):
        raise Blocked('nonempty_editor')
    subj.iface_value.SetValue(expect['subject'])
    deadline = time.monotonic()+4
    while time.monotonic()<deadline:
        dlg,subj,body = fields(win)
        if value(subj)==expect['subject']:
            break
        time.sleep(.12)
    if value(subj)!=expect['subject'] or value(body):
        raise Blocked('subject_or_body_changed')
    body.iface_value.SetValue(expect['body'])
    time.sleep(.5)
    result = check(win,expect)
    return dict(status='local_match' if all(result.values()) else 'unverified',**result)


def drafts(win):
    doc = gmail(win)
    if doc.descendants(control_type='Window'):
        raise Blocked('close_editor_first')
    links = [el for el in doc.descendants(control_type='Hyperlink')
             if 'n0' in el.element_info.class_name.split()
             and re.match(r'^(“草稿”|草稿$|Drafts\b)',el.window_text())]
    one(links,'drafts_not_unique').iface_invoke.Invoke()
    return dict(status='requested',action='drafts')


def reopen(win,expect):
    doc = gmail(win)
    if urlsplit(doc.iface_value.CurrentValue).fragment!='drafts' or doc.descendants(control_type='Window'):
        raise Blocked('select_drafts_first')
    matches = draft_links(doc,expect['subject'])
    one(matches,'draft_not_unique').iface_invoke.Invoke()
    timeout = time.monotonic()+8
    while time.monotonic()<timeout:
        time.sleep(.25)
        try:
            result=check(win,expect)
        except Blocked:
            continue
        if all(result.values()):
            return dict(status='verified',reopened=True,**result)
    return dict(status='unverified',reason='reopen_or_content_mismatch')


def draft_action(leaf,win,opts):
    import sys,json
    from xy_chrome import valid_draft
    if opts.get('confirm')!='DRAFT':
        raise Blocked('confirmation_required')
    if sys.stdin is None or sys.stdin.isatty():
        raise Blocked('pipe_json_via_stdin')
    data = json.loads(sys.stdin.readline(16384))
    if not valid_draft(data):
        raise Blocked('invalid_draft')
    if leaf=='reopen':
        return reopen(win,data)
    if leaf=='write':
        return write_blank(win,data)
    result = check(win,data)
    if leaf=='save' and all(result.values()):
        return save(win,data)
    return dict(status='verified' if all(result.values()) else 'unverified',**result)


def page_action(win,leaf,opts):
    doc = document(win)
    url = urlsplit(doc.iface_value.CurrentValue)
    if url.scheme not in ('http','https') or not url.hostname or url.hostname!=opts['host']:
        raise Blocked('stale_host')
    if leaf=='read':
        if opts.get('confirm')!='READ':
            raise Blocked('confirmation_required')
        text = doc.iface_text.DocumentRange.GetText(8000)
        if opts.get('query'):
            text = '\n'.join(line for line in text.splitlines() if opts['query'] in line)
        return dict(status='ok',host=url.hostname,text=text[:8000],limit=8000)
    if opts['direction'] not in ('up','down'):
        raise Blocked('invalid_direction')
    scroll = doc.iface_scroll
    if not scroll.CurrentVerticallyScrollable:
        raise Blocked('not_scrollable')
    before = scroll.CurrentVerticalScrollPercent
    # UIA ScrollAmount.NoAmount (2), LargeIncrement (3), LargeDecrement (0)
    scroll.Scroll(2,3 if opts['direction']=='down' else 0)
    time.sleep(.2)
    after = scroll.CurrentVerticalScrollPercent
    return dict(status='verified' if before!=after else 'unverified',before=before,after=after)


def identity(win):
    current = one([t for t in tabs(win) if t.is_selected()],'ambiguous_tab')
    url = urlsplit(gmail(win).iface_value.CurrentValue)
    return tuple(current.element_info.element.GetRuntimeId()),url.path


def ensure_target(win,expected):
    if identity(win)!=expected:
        raise Blocked('changed_tab_or_account')


def wait_for(test,seconds=7):
    end = time.monotonic()+seconds
    while time.monotonic()<end:
        if test():
            return
        time.sleep(.18)
    raise Blocked('state_not_confirmed')


def draft_links(doc,subject):
    return [el for el in doc.descendants(control_type='Hyperlink')
            if 'xS' in el.element_info.class_name.split()
            and el.window_text().split('\xa0-\xa0',1)[0].strip()==subject]


def show_drafts(win):
    if urlsplit(gmail(win).iface_value.CurrentValue).fragment!='drafts':
        drafts(win)
    wait_for(lambda:urlsplit(gmail(win).iface_value.CurrentValue).fragment=='drafts')


def save(win,data):
    dlg,subj,body = fields(win)
    if value(subj)!=data['subject'] or value(body)!=data['body']:
        raise Blocked('changed_content')
    one(find(dlg,'Button',('保存并关闭','Save & close','Save & Close')),'save_missing').iface_invoke.Invoke()
    wait_for(lambda:not gmail(win).descendants(control_type='Window'))
    return dict(status='closed',action='save_and_close')


def editor_ready(win):
    dialogs = gmail(win).descendants(control_type='Window')
    return len(dialogs)==1 and bool(find(dialogs[0],'Edit',SUBJECT))


def expand(win):
    dlg = one(gmail(win).descendants(control_type='Window'),'require_one_editor')
    if dlg.window_text() not in ('撰写： 新邮件','Compose: New Message'):
        raise Blocked('editor_already_open')
    button = one(find(dlg,'Button',('最大化','Maximize')),'editor_already_open')
    button.iface_expand_collapse.Expand()
    return dict(status='requested',action='expand_editor')


def workflow(win,expected,data,confirmation):
    from xy_chrome import valid_draft
    if confirmation!='DRAFT' or not valid_draft(data):
        raise Blocked('confirmation_or_data_missing')
    ensure_target(win,expected)
    if gmail(win).descendants(control_type='Window'):
        raise Blocked('editor_already_open')
    show_drafts(win)
    ensure_target(win,expected)
    if draft_links(gmail(win),data['subject']):
        raise Blocked('subject_already_visible')
    begin(win)
    wait_for(lambda:gmail(win).descendants(control_type='Window'))
    ensure_target(win,expected)
    dialogs = gmail(win).descendants(control_type='Window')
    if len(dialogs)==1 and find(dialogs[0],'Button',('最大化','Maximize')):
        expand(win)
    wait_for(lambda:editor_ready(win))
    ensure_target(win,expected)
    result = write_blank(win,data)
    if result['status']!='local_match':
        return result
    ensure_target(win,expected)
    save(win,data)
    ensure_target(win,expected)
    show_drafts(win)
    wait_for(lambda:draft_links(gmail(win),data['subject']))
    ensure_target(win,expected)
    return reopen(win,data)


def selected_window(handle):
    return one([w for w in windows() if w.handle==handle],'specify_window')


def execute(leaf,opts):
    try:
        matches = [w for w in windows() if 'window' not in opts or w.handle==opts['window']]
        if leaf=='tabs':
            return dict(status='ok',tabs=[dict(window=w.handle,index=i,active=bool(t.is_selected()),
                        title=t.window_text()) for w in matches for i,t in enumerate(tabs(w))])
        win = one(matches,'specify_window')
        if leaf in ('read','scroll'):
            return page_action(win,leaf,opts)
        if leaf=='select':
            choices = tabs(win)
            index = opts['index']
            if index<0 or index>=len(choices) or choices[index].window_text()!=opts['title']:
                raise Blocked('stale_tab')
            choices[index].iface_selection_item.Select()
            wait_for(lambda:choices[index].is_selected(),2)
            return dict(status='verified',window=win.handle)
        if leaf=='current':
            return dict(status='ok',**info(win))
        if leaf=='drafts':
            return drafts(win)
        if leaf in ('write','check','save','reopen'):
            return draft_action(leaf,win,opts)
        if leaf=='compose':
            if win.is_minimized():
                win.restore()
            doc = gmail(win)
            dialogs = doc.descendants(control_type='Window')
            if dialogs:
                return expand(win)
            return begin(win)
        raise Blocked('unknown_operation')
    except Blocked as exc:
        return dict(status='blocked',reason=str(exc))
    except Exception as exc:
        return dict(status='unverified',reason=type(exc).__name__)
