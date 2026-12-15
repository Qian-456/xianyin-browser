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


def read_key(node,kind):
    name = node.CurrentName or ''
    key = classify(kind,name)
    if key or kind not in (50000,50003,50004,50031):
        return key
    try:
        return classify(kind,name,node.CurrentHelpText or '',node.CurrentAutomationId or '')
    except Exception:
        return None


def inspect(h,pid,action,want):
    from . import native
    from pywinauto.uia_defines import IUIA
    from pywinauto.uia_element_info import UIAElementInfo
    from .app_launch import exposed
    api = IUIA()
    walker = api.iuia.ControlViewWalker
    def valid():
        return native.pid(h)==pid and exposed(h)
    if not valid():
        return ['window']
    nodes = [UIAElementInfo(h).element]
    found,labels = [],set()
    limit = False
    eligible = named = 0
    for node in nodes:
        kind = node.CurrentControlType
        if node.CurrentIsPassword or kind in SKIP or not node.CurrentIsEnabled:
            continue
        if kind in ROLES and not node.CurrentIsOffscreen:
            name = node.CurrentName or ''
            eligible += 1
            named += bool(name)
            key = canonical(name)
            if key and key!='功能' and (kind!=50004 or key in ('搜索框','地址栏')):
                labels.add(key)
                if key==want:
                    found.append((kind,node))
        if kind in (50004,50020,50007,50029):
            continue
        child = walker.GetFirstChildElement(node)
        while child:
            if len(nodes)>=400:
                limit = True
                break
            nodes.append(child)
            child = walker.GetNextSiblingElement(child)
    if not valid():
        return ['window']
    if action=='统计':
        return ['counts',len(nodes),eligible,named,int(limit)]
    if action=='列出':
        return ['listed',*sorted(labels)] if labels else ['missing']
    if limit:
        return ['limited']
    if len(found)!=1:
        return ['multiple' if found else 'missing']
    kind,node = found[0]
    if action=='找到':
        return ['found',ROLES[kind]]
    if action!='打开' or node.CurrentIsOffscreen or not node.CurrentIsEnabled or canonical(node.CurrentName or '')!=want:
        return ['window']
    if kind==50004:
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
