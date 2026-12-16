"""Opt-in Chrome UI Automation. Only named fields, no submit or arbitrary clicks."""
import base64
import re
import time
from urllib.parse import parse_qs, urlencode, urlsplit, unquote

from public_target import public_url
from xy_chrome import launch
from xy_tabs import Blocked, document, one, selected_window


def require(condition, reason):
    if not condition:
        raise Blocked(reason)


def destination(raw):
    if not isinstance(raw,str):
        return None
    try:
        u = urlsplit(raw)
        if u.scheme=='https' and u.netloc in ('www.bing.com','cn.bing.com') and u.path=='/ck/a':
            encoded = parse_qs(u.query).get('u',[])
            if len(encoded)!=1 or not encoded[0].startswith('a1'):
                return None
            raw = base64.urlsafe_b64decode(encoded[0][2:]+'===').decode('utf8')
        if not public_url(raw) or '\\' in raw or re.search(r'(?i)(?:access_token|code|signature|secret|api_key|auth|redirect|next)=',unquote(raw)):
            return None
        return raw
    except (ValueError,UnicodeError):
        return None


def page(win,opts):
    doc = document(win)
    raw = doc.iface_value.CurrentValue
    u = urlsplit(raw)
    require(u.scheme=='https' and u.hostname and not u.username,'https_required')
    if 'host' in opts:
        require(u.hostname==opts['host'],'stale_host')
    else:
        require(raw==opts['url'] and destination(raw)==raw,'stale_or_restricted_url')
    return doc


def links(doc,query='',exact=False):
    rows = []
    seen = set()
    for el in doc.descendants(control_type='Hyperlink')[:500]:
        name = el.window_text().strip()
        if not name or (name!=query if exact else query.casefold() not in name.casefold()):
            continue
        try:
            url = destination(el.iface_value.CurrentValue)
        except Exception:
            continue
        if url and (name,url) not in seen:
            rows.append(dict(name=name,url=url))
            seen.add((name,url))
            if not exact and len(rows)>=40:
                break
    return rows


def locate(doc,query):
    require(0<len(query.strip())<=160,'invalid_query')
    text = doc.iface_text.DocumentRange.GetText(100000)
    hit = re.search(re.escape(query),text,re.I)
    if not hit:
        return dict(status='not_found',scanned=len(text))
    result = dict(status='ok',offset=hit.start(),in_view=False,
                  snippet=text[max(0,hit.start()-40):hit.end()+70])
    # Chrome's DocumentRange.FindText can return a displaced range on long pages.
    # Only scroll a text node whose own accessible name contains the requested text.
    for node in doc.descendants(control_type='Text')[:1500]:
        if query.casefold() not in node.window_text().casefold():
            continue
        try:
            node.iface_scroll_item.ScrollIntoView()
            for _ in range(6):
                time.sleep(.1)
                box,view = node.rectangle(),doc.rectangle()
                if (not node.element_info.element.CurrentIsOffscreen and
                        max(box.top,view.top)<min(box.bottom,view.bottom) and
                        max(box.left,view.left)<min(box.right,view.right)):
                    result['in_view'] = True
                    break
        except Exception:
            result['in_view'] = False
        break
    return result


KINDS = {'fill':'Edit','choose':'ComboBox','toggle':'CheckBox','radio':'RadioButton'}
PRIVATE = re.compile(r'密码|凭证|验证码|支付|银行卡|信用卡|口令|密钥|收件人|转账|删除|提交|发送|授权|'
                     r'password|passcode|otp|card.number|security.code|token|submit|send|checkout|payment',re.I)


def field_key(el):
    info = el.element_info
    if info.element.CurrentIsPassword or not info.element.CurrentIsEnabled:
        return None
    name = el.window_text().strip(' \ufffc\r\n')
    ident = info.automation_id
    if PRIVATE.search(name+' '+ident):
        return None
    if info.control_type=='Edit':
        if el.iface_value.CurrentIsReadOnly:
            return None
        if name and name==el.iface_value.CurrentValue:
            name=''
    return '#'+ident if ident else name


def controls(doc):
    rows = []
    for action,kind in KINDS.items():
        for el in doc.descendants(control_type=kind)[:60]:
            key = field_key(el)
            if key:
                rows.append(dict(action=action,field=key))
    return rows


def choose(el,want,guard):
    dropdown = el.iface_expand_collapse
    require(dropdown.CurrentExpandCollapseState==0,'dropdown_busy')
    dropdown.Expand()
    try:
        deadline = time.monotonic()+2
        while time.monotonic()<deadline:
            time.sleep(.1)
            items = el.descendants(control_type='ListItem')
            if items:
                break
        option = one([i for i in items if i.window_text()==want and i.is_enabled()],
                     'option_missing_or_ambiguous')
        guard()
        option.iface_selection_item.Select()
        time.sleep(.15)
    finally:
        if dropdown.CurrentExpandCollapseState==1:
            dropdown.Collapse()


def settled(guard,verified):
    deadline = time.monotonic()+2.5
    first = None
    while time.monotonic()<deadline:
        time.sleep(.12)
        guard()
        if verified():
            now = time.monotonic()
            if first is None:
                first = now
            elif now-first>=.35:
                return True
        elif first is not None:
            return False
    return False


def change(win,leaf,opts):
    require(opts['confirm']=='APPLY','confirmation_required')
    require(not win.is_minimized(),'restore_window_first')
    doc = page(win,opts)
    key = opts['field']
    require(bool(key.strip()),'invalid_field')
    original = doc.element_info.element.GetRuntimeId()

    def guard():
        require(not win.is_minimized(),'restore_window_first')
        require(page(win,opts).element_info.element.GetRuntimeId()==original,'changed_document')

    def lookup():
        return one([a for a in doc.descendants(control_type=KINDS[leaf]) if field_key(a)==key],
                   'field_missing_or_ambiguous')

    el = lookup()
    identity = el.element_info.element.GetRuntimeId()
    want = opts.get('value','')
    changed = False
    time.sleep(.16)
    guard()
    el = lookup()
    require(el.element_info.element.GetRuntimeId()==identity,'changed_field')
    if leaf in ('fill','choose'):
        require(0<len(want)<=300 and want.isprintable(),'invalid_value')
        pattern = el.iface_value
        require(not pattern.CurrentIsReadOnly,'readonly')
        before = pattern.CurrentValue
        if leaf=='fill':
            require(not before or before==want,'nonempty_field')
        if before!=want:
            if leaf=='choose':
                choose(el,want,guard)
            else:
                pattern.SetValue(want)
            changed = True
        def verified():
            return el.iface_value.CurrentValue==want
    elif leaf=='toggle':
        require(want in ('on','off'),'invalid_state')
        state = int(want=='on')
        pattern = el.iface_toggle
        require(pattern.CurrentToggleState in (0,1),'indeterminate')
        if pattern.CurrentToggleState!=state:
            pattern.Toggle()
            changed = True
        def verified():
            return el.iface_toggle.CurrentToggleState==state
    else:
        if not el.iface_selection_item.CurrentIsSelected:
            el.iface_selection_item.Select()
            changed = True
        def verified():
            return bool(el.iface_selection_item.CurrentIsSelected)
    if not settled(guard,verified):
        return dict(status='unverified',reason='readback_mismatch')
    return dict(status='verified',changed=changed)


def execute(leaf,opts,*,opener=None):
    open_url = opener or launch
    try:
        if leaf=='visit':
            url = destination(opts['url'])
            require(url and url==opts['url'],'restricted_url')
            return open_url(url)
        if leaf=='search':
            q = opts['query'].strip()
            require(0<len(q)<=160 and q.isprintable() and not PRIVATE.search(q),'invalid_query')
            return open_url('https://www.bing.com/search?'+urlencode(dict(q=q)))
        win = selected_window(opts['window'])
        if leaf in KINDS:
            return change(win,leaf,opts)
        doc = page(win,opts)
        if leaf=='follow':
            original = doc.iface_value.CurrentValue
            require(opts['confirm']=='OPEN','confirmation_required')
            row = one(links(doc,opts['name'],True),'link_missing_or_ambiguous')
            require(row['url']==opts['url'],'changed_destination')
            require(page(win,opts).iface_value.CurrentValue==original,'stale_page')
            return open_url(row['url'])
        require(opts.get('confirm')=='READ','confirmation_required')
        if leaf=='links':
            return dict(status='ok',items=links(doc,opts.get('query','')))
        if leaf=='find':
            require(not win.is_minimized(),'restore_window_first')
            return locate(doc,opts['query'])
        if leaf=='controls':
            return dict(status='ok',items=controls(doc))
        raise Blocked('unsupported')
    except Blocked as exc:
        return dict(status='blocked',reason=str(exc))
    except Exception as exc:
        return dict(status='unverified',reason=type(exc).__name__)
