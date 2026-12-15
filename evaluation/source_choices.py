"""Rank already collected, unread public links without another model request."""
import re
from urllib.parse import urlsplit,unquote
from compact_loop import terms,host,page_key,overlaps

STOP=set('the and that for from this which how did are was were with what when first last more you how many between according have their its other into list task identify find data source'.split())

def words(s):
    return terms(s.replace('_',' ').replace('-',' '))-STOP

def scope(query):
    m=re.search(r'(?:^|\s)site:([a-z0-9.-]+\.[a-z]{2,})(?:/|\s|$)',query,re.I)
    return m[1].lower().removeprefix('www.') if m else ''

def pool(tools,focus,limit=5):
    obs=tools.log['observations']
    recent=obs[-1] if obs else {}
    query=recent.get('value','') if recent.get('action')=='search' else ''
    domain=scope(query)
    q=words(query); goal=words(tools.goal); active=words(focus)
    original=set()
    for item in obs:
        if item['action']=='search':
            original.update(page_key(url) for url,_ in item.get('links',[]))
    fresh={page_key(u) for u,_ in recent.get('links',[])}
    ranked=[]
    for i,(url,label) in tools.links.items():
        key=page_key(url)
        if ('read',key) in tools.seen or overlaps(url,tools.blocked):continue
        h=host(url)
        if domain and not (h==domain or h.endswith('.'+domain)):continue
        path=unquote(urlsplit(url).path)
        title=words(label)
        tokens=title|words(path)
        # Repeated query text in a generated results URL is weak evidence.
        if re.search(r'/(?:search|results|crossword-solver|tag|tags|photos)(?:/|$)',path,re.I):
            if len(words(path)&(goal|q))>=3 or re.search(r'[?&](?:q|query|search)=',url,re.I):continue
        if re.search(r'/(?:login|signup|careers|jobs|sign-in)(?:/|$)',path,re.I):continue
        if re.search(r'^(?:all items matching|jump to content|search results|skip to content)\b',label,re.I):continue
        if label.strip().isdigit() and label.strip() not in goal|active|q:continue
        score=(2*len(tokens&active)+len(tokens&goal)+2*len(tokens&q)
              +4*len(words(h.replace('.',' '))&goal)+2*(key in original)+6*(key in fresh and bool(query)))
        if not tokens&(goal|active|q) and key not in original and not domain:continue
        if not title and not tokens&goal:continue
        ranked.append((score,i,h,path,label))
    out=[];counts={}
    for score,i,h,path,label in sorted(ranked,key=lambda row:-row[0]):
        if counts.get(h,0)>=2 and not domain:continue
        out.append([i,h+path[:48],label[:92]])
        counts[h]=counts.get(h,0)+1
        if len(out)>=limit:break
    return out
