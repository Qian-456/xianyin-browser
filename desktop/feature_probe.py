"""Short-lived UIA navigation. Only canonical labels and status leave this process."""
import json
import os
import re
import sys
import time
from .features import KEYS,READ_ONLY

META = {}
ROLES = {50000:'Button',50003:'ComboBox',50031:'SplitButton',50004:'Edit',50011:'MenuItem',50019:'TabItem',50024:'TreeItem'}
SKIP = {50008,50028,50029,50030,50036,50037}  # lists, grids, documents, title bars


def canonical(name):
    name = re.sub(r'[（(]&?[a-z0-9][)）]|&|\s+|…|\.\.\.', '',name.split('\t')[0].casefold())
    name = re.sub(r'(?:ctrl|alt|shift)\+[a-z0-9+]+$','',name)
    return KEYS.get(re.sub(r'[(（](?:(?:ctrl|alt|shift)\+[\w+\-]+|f\d{1,2})[)）]$','',name))


def structured_tag(identifier):
    # Require a complete role token and a complete semantic stem, never a substring.
    s = re.sub(r'[_\-.\s]','',identifier.casefold())
    stem = re.fullmatch(r'(?:(?:btn|cmd|action)([a-z]+)|([a-z]+?)(?:btn|button|toolbutton|action|lineedit|textbox|editbox|textinput))',s)
    if not stem:
        return None
    token = stem[1] or stem[2]
    return {'settings':'设置','preferences':'设置','options':'设置','setting':'设置',
            'mainmenu':'菜单','appmenu':'菜单','menubar':'菜单','menu':'菜单',
            'search':'搜索框','find':'搜索框','quicksearch':'搜索框',
            'zoomout':'缩小','zoomin':'放大','back':'返回','forward':'前进',
            'refresh':'刷新','reload':'刷新','fullscreen':'全屏','help':'帮助'}.get(token)


def classify(kind,name,help_text='',identifier=''):
    label = canonical(name)
    if not label:
        label = canonical(help_text)
    if not label and not name:
        token = re.sub(r'[_\-. ]','',identifier).casefold()
        label = {'searchbox':'搜索框','searchedit':'搜索框','searchinput':'搜索框',
                 'searchfield':'搜索框','searchbutton':'查找按钮','settingsbutton':'设置',
                 'btnsettings':'设置','menubutton':'菜单','mainmenubutton':'菜单',
                 'appmenubutton':'菜单','btnmenu':'菜单'}.get(token) or structured_tag(identifier)
    if kind in (50003,50004):
        return label if label in ('搜索框','地址栏') else None
    if label=='搜索框':
        return '查找按钮'
    if label not in (None,'功能','地址栏'):
        return label


def read_key(node,kind,name,cached=False):
    key = classify(kind,name)
    if key:
        return key
    try:
        help_text = node.CachedHelpText if cached else node.CurrentHelpText
        identifier = node.CachedAutomationId if cached else node.CurrentAutomationId
        key = classify(kind,name,help_text or '',identifier or '')
        if not key and not name:
            # Legacy MSAA providers sometimes supply only a name or description.
            for prop in (30092,30094):
                value = node.GetCurrentPropertyValue(prop)
                if isinstance(value,str):
                    key = classify(kind,value)
                    if key:
                        break
    except Exception:
        pass
    return key


def specificity(key,raw):
    if key!='菜单':
        return 1
    text = ''.join(raw.casefold().split())
    # A generic "More" can be local to a panel. Prefer an explicit main menu.
    if text in ('主菜单','mainmenu','应用菜单','appmenu'):
        return 3
    if text in ('菜单','menu','设置及其他','settingsandmore') or text.startswith('自定义及控制'):
        return 2
    return 1


def narrow_menu(matches):
    if len(matches)<2:
        return matches
    scored = [(specificity('菜单',node.CurrentName or ''),kind,node) for kind,node in matches]
    best = max(value for value,_,_ in scored)
    return [(kind,node) for value,kind,node in scored if value==best]


def shell_items(document,api):
    # Only the first rows of a desktop shell. Never use these for invocation.
    from collections import deque
    root = document.CurrentBoundingRectangle
    width,height = root.right-root.left,root.bottom-root.top
    if width<200 or height<100:
        return [],False
    bottom = root.top+min(135,height//3)
    cache = api.iuia.CreateCacheRequest()
    for prop in (30003,30010,30019,30022,30001):
        cache.AddProperty(prop)
    pending = deque([(document,0)])
    items = []
    budget = 250
    while pending:
        parent,depth = pending.popleft()
        children = parent.FindAllBuildCache(2,api.iuia.ControlViewCondition,cache)
        budget -= children.Length
        if budget<0:
            return [],True
        for i in range(children.Length):
            node = children.GetElement(i)
            kind = node.CachedControlType
            if node.CachedIsPassword or not node.CachedIsEnabled or kind in SKIP:
                continue
            rect = node.CachedBoundingRectangle
            if rect.top>=bottom or rect.bottom<=root.top:
                continue
            if kind in (50000,50003,50004,50011,50019,50031):
                if (not node.CachedIsOffscreen and rect.left>=root.left and rect.right<=root.right
                        and rect.right>rect.left and rect.bottom>rect.top and rect.bottom<=bottom):
                    items.append(node)
            elif kind in (50009,50010,50021,50025,50026,50033) and depth<9:
                pending.append((node,depth+1))
    return items,False


def embedded_allowed(h,action,eligible):
    if eligible or action not in ('统计','列出','找到'):
        return False
    from .feature_run import process_name
    from .features import APPS
    browsers = {exe for group in ('Chrome','Edge','360安全浏览器') for exe in APPS[group]}
    exe = process_name(h)
    return bool(exe and exe not in browsers)


def caption(node,control):
    children = node.FindAll(2,control)
    if children.Length!=1:
        return None
    child = children.GetElement(0)
    if (child.CurrentControlType==50020 and not child.CurrentIsPassword
            and child.CurrentIsEnabled and not child.CurrentIsOffscreen):
        return classify(50000,child.CurrentName or '')
    return None


def raw_fallback(raw,action,labels,limit,eligible):
    return not raw and not labels and not limit and action in ('找到','列出') and eligible<5


def inspect(h,pid,action,want,raw=False):
    from . import native
    from pywinauto.uia_defines import IUIA
    from pywinauto.uia_element_info import UIAElementInfo
    from .app_launch import exposed
    api = IUIA()
    cache = api.iuia.CreateCacheRequest()
    cache.TreeScope = 1
    # One provider round trip per sibling group. Never request values or text patterns.
    for prop in (30003,30010,30019,30022,30005,30011,30013):
        cache.AddProperty(prop)
    control = api.iuia.RawViewCondition if raw else api.iuia.ControlViewCondition
    def valid():
        return native.pid(h)==pid and exposed(h)
    if not valid():
        return ['window']
    nodes = [(UIAElementInfo(h).element.BuildUpdatedCache(cache),False)]
    found,labels = [],set()
    unnamed = []
    limit = False
    eligible = named = documents = 0
    for node,in_bar in nodes:
        kind = node.CachedControlType
        documents += kind==50030
        if node.CachedIsPassword or kind in SKIP-{50037} or not node.CachedIsEnabled:
            continue
        if kind==50010 and not node.CachedIsOffscreen:
            # A system menu bar owns window commands, not an app menu.
            if canonical(node.CurrentName or '')=='菜单':
                labels.add('菜单')
                if want=='菜单':
                    found.append((kind,node))
        if (kind in ROLES or in_bar and kind==50025) and not node.CachedIsOffscreen:
            name = node.CachedName or ''
            eligible += 1
            named += bool(name)
            key = read_key(node,kind,name,True)
            if not name and not key and kind==50000:
                unnamed.append(node)
            if key:
                labels.add(key)
                if key==want:
                    found.append((kind,node))
        if kind in (50003,50004,50020,50007,50029):
            continue
        # Retrieve only direct children. Keep account and document subtrees closed.
        children = node.FindAllBuildCache(2,control,cache)
        room = 400-len(nodes)
        size = children.Length
        limit |= size>room
        nodes.extend((children.GetElement(i),kind in (50010,50021,50037))
                     for i in range(min(size,room)))
    if documents==1 and embedded_allowed(h,action,eligible) and valid():
        document = next(n for n,_ in nodes if n.CachedControlType==50030)
        if not document.CachedIsPassword and document.CachedIsEnabled and not document.CachedIsOffscreen:
            items,truncated = shell_items(document,api)
            limit |= truncated
            for node in items:
                kind = node.CachedControlType
                name = node.CurrentName or ''
                eligible += 1
                named += bool(name)
                key = read_key(node,kind,name)
                if key:
                    labels.add(key)
                    if key==want:
                        found.append((kind,node))
    if not valid():
        return ['window']
    if action=='统计':
        return ['counts',len(nodes),eligible,named,int(limit),documents,len(unnamed)]
    # Some providers wrap icon buttons around one accessible caption.
    if action in ('找到','列出') and not limit:
        for node in unnamed:
            key = caption(node,control)
            if key:
                labels.add(key)
                if key==want:
                    found.append((50000,node))
    if raw_fallback(raw,action,labels,limit,eligible):
        # Providers can mark toolbar wrappers as layout-only. A bounded second
        # read may expose their children. Do not merge different snapshots.
        return inspect(h,pid,action,want,True)
    if (unnamed and not limit and not found and action in ('找到','列出')
            and want!='搜索框' and os.getenv('XY_LOCAL_OCR')=='1' and valid()):
        from .feature_ocr import observe
        try:
            started = time.perf_counter()
            visual,tiles,cold = observe(h,unnamed,classify)
            META.update(ocr_ms=round((time.perf_counter()-started)*1000,2),ocr_tiles=tiles,ocr_misses=cold,local_ocr_batches=int(cold>0))
            if not valid():
                return ['window']
            if visual:
                # Do not click or promote an uncorroborated OCR guess to UIA success.
                META['visual_candidates'] = sorted(set(k for k,n in visual))
                if action=='找到' and any(k==want for k,n in visual):
                    return ['visual_hint']
        except Exception:
            META['ocr_unavailable'] = True
    if action=='列出':
        return ['listed',*sorted(labels)] if labels else ['missing']
    if limit:
        return ['limited']
    if action=='找到' and want=='菜单':
        found = narrow_menu(found)
    if len(found)!=1:
        return ['multiple' if found else 'missing']
    kind,node = found[0]
    if action=='找到':
        if (node.CurrentIsOffscreen or not node.CurrentIsEnabled or node.CurrentIsPassword
                or node.CurrentControlType!=kind or (read_key(node,kind,node.CurrentName or '')!=want
                    and (kind!=50000 or node.CurrentName or caption(node,control)!=want))
                or not valid()):
            return ['window']
        return ['found',ROLES.get(kind,'BarItem')]
    if want in READ_ONLY or kind not in ROLES:
        return ['unsupported']
    if action!='打开' or node.CurrentIsOffscreen or not node.CurrentIsEnabled or canonical(node.CurrentName or '')!=want:
        return ['window']
    if kind in (50003,50004):
        node.SetFocus()
        return ['focused' if node.CurrentHasKeyboardFocus else 'requested']
    if kind in (50019,50024):
        methods = [(10010,'SelectionItem','Select','CurrentIsSelected')]
    else:
        methods = [(10005,'ExpandCollapse','Expand','CurrentExpandCollapseState'),
                   (10000,'Invoke','Invoke',None)]
    for number,interface,method,state in methods:
        try:
            obj = node.GetCurrentPattern(number)
            if not obj:
                continue
            pattern = obj.QueryInterface(getattr(api.ui_automation_client,'IUIAutomation'+interface+'Pattern'))
        except Exception:
            continue
        if not valid():
            return ['window']
        if state and getattr(pattern,state)==1:
            return ['opened']
        getattr(pattern,method)()
        if state:
            for _ in range(10):
                if getattr(pattern,state)==1:
                    return ['opened']
                time.sleep(.03)
        return ['requested']
    return ['unsupported']


if __name__=='__main__':
    for line in sys.stdin.buffer:
        META.clear()
        try:
            result = inspect(*json.loads(line))
        except Exception:
            result = ['provider']
        print(json.dumps([result,META],ensure_ascii=True),flush=True)
