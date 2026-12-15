"""Short-lived UIA navigation. Only canonical labels and status leave this process."""
import json
import re
import sys
import time
from .features import KEYS,READ_ONLY

ROLES = {50000:'Button',50003:'ComboBox',50031:'SplitButton',50004:'Edit',50011:'MenuItem',50019:'TabItem',50024:'TreeItem'}
SKIP = {50008,50028,50029,50030,50036,50037}  # lists, grids, documents, title bars


def canonical(name):
    name = re.sub(r'[（(]&?[a-z0-9][)）]|&|\s+|…|\.\.\.', '',name.split('\t')[0].casefold())
    name = re.sub(r'(?:ctrl|alt|shift)\+[a-z0-9+]+$','',name)
    return KEYS.get(re.sub(r'[(（](?:(?:ctrl|alt|shift)\+[\w+\-]+|f\d{1,2})[)）]$','',name))


def classify(kind,name,help_text='',identifier=''):
    label = canonical(name)
    if not label:
        label = canonical(help_text)
    if not label and not name:
        token = re.sub(r'[_\-. ]','',identifier).casefold()
        label = {'searchbox':'搜索框','searchedit':'搜索框','searchinput':'搜索框',
                 'searchfield':'搜索框','searchbutton':'查找按钮','settingsbutton':'设置',
                 'btnsettings':'设置','menubutton':'菜单','mainmenubutton':'菜单',
                 'appmenubutton':'菜单','btnmenu':'菜单'}.get(token)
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


def inspect(h,pid,action,want):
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
    control = api.iuia.ControlViewCondition
    def valid():
        return native.pid(h)==pid and exposed(h)
    if not valid():
        return ['window']
    nodes = [(UIAElementInfo(h).element.BuildUpdatedCache(cache),False)]
    found,labels = [],set()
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
    if not valid():
        return ['window']
    if action=='统计':
        return ['counts',len(nodes),eligible,named,int(limit),documents]
    if action=='列出':
        return ['listed',*sorted(labels)] if labels else ['missing']
    if limit:
        return ['limited']
    if len(found)!=1:
        return ['multiple' if found else 'missing']
    kind,node = found[0]
    if action=='找到':
        if (node.CurrentIsOffscreen or not node.CurrentIsEnabled or node.CurrentIsPassword
                or node.CurrentControlType!=kind or read_key(node,kind,node.CurrentName or '')!=want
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
        try:
            result = inspect(*json.loads(line))
        except Exception:
            result = ['provider']
        print(json.dumps(result,ensure_ascii=True),flush=True)
