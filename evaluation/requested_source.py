"""Route explicit public source requests to observed URLs and check literal numeric evidence."""
from dataclasses import dataclass
import re
from urllib.parse import urlsplit, unquote
from compact_loop import page_key, overlaps, terms

def key(text):
    return re.sub(r'[\W_]+','',text.casefold())

@dataclass(frozen=True)
class Source:
    site:str
    title:str=''
    named:bool=False

    def matches(self,url):
        u=urlsplit(url)
        h=(u.hostname or '').lower().rstrip('.')
        if u.scheme!='https' or u.username is not None:return False
        if self.named:
            labels=h.split('.')
            if len(labels)<2 or labels[-1] not in ('org','edu','net','com','gov') or key(labels[-2])!=self.site:return False
        elif h!=self.site and not h.endswith('.'+self.site):return False
        if not self.title:return True
        return key(unquote(u.path.rstrip('/').split('/')[-1]))==self.title

TITLE=re.compile(r'\b([A-Z][\w-]+) page (?:for|on|about) (?:the )?([A-Z][\w-]*(?: [A-Z][\w-]*){0,6})\b')

def first_title(goal):
    match=TITLE.search(goal)
    if match and requested(goal).title:
        query=' '.join(match.groups())
        if len(query)<=120:return query

def concise(query):
    """Shorten plain overlong word lists only. Leave restricted syntax to the normal validator."""
    if len(query)<=180 or not re.fullmatch(r'[\w\s–-]+',query):return query
    if re.search(r'password|token|api.?key|密码|验证码',query,re.I):return query
    selected=[]
    for word in dict.fromkeys(query.split()):
        if word.lower() in ('a','an','the','and','from','with','was','were','of','by','that','which','this','for','to'):continue
        if len(' '.join(selected+[word]))>120:break
        selected.append(word)
    return ' '.join(selected) or query

def requested(goal):
    explicit=re.search(r'\b(?:from|on|using|according to|use)\s+((?:[a-z0-9-]+\.)+[a-z]{2,24})\b',goal,re.I)
    if explicit:return Source(explicit[1].lower().removeprefix('www.'))
    page=TITLE.search(goal)
    if page:return Source(key(page[1]),key(page[2]),True)
    name=re.search(r'(?i:\baccording to) ([A-Z][\w-]*(?: [A-Z][\w-]*){1,6}),',goal)
    if name:return Source(key(name[1]),named=True)

def choose(spec,tools):
    if not spec or any(spec.matches(url) for url,_ in tools.pages.values()):return
    candidates=[]
    for i,(url,label) in tools.links.items():
        if not spec.matches(url) or overlaps(url,tools.blocked) or ('read',page_key(url)) in tools.seen:continue
        score=len(terms(label)&terms(tools.goal))
        if score or spec.title:candidates.append((score,-i))
    if candidates:return -max(candidates)[1]

def evidence(spec,pages,goal):
    matching={}
    if not spec:return matching
    for sid,(url,body) in pages.items():
        if not spec.matches(url):continue
        chunks=[]
        for m in re.finditer(r'\d[\d,.\u2009]*',body):
            left=max(m.start()-110,0)
            snippet=body[left:m.end()+105]
            score=len(terms(snippet)&terms(goal))
            if score:chunks.append((score,left,snippet))
        selected=[]
        for _,left,snippet in sorted(chunks,key=lambda x:-x[0]):
            if all(abs(left-pos)>180 for pos,_ in selected):selected.append((left,snippet))
            if len(selected)==3:break
        matching[sid]=[url,' … '.join(s for _,s in sorted(selected))]
    return matching

def verify(result,required,sources):
    if not result.get('answer'):return result
    refs=result.get('support') or []
    valid=set(required).intersection(s for s in refs if isinstance(s,str))
    calc=result.get('calculation')
    if isinstance(calc,dict) and calc.get('method')=='chart_interval' and calc.get('evidence') and any(
            calc['evidence'] in sources[s][1] for s in valid):return result
    raw=result.get('original')
    quote=str(result.get('source_quote') or (raw.get('source_quote') if isinstance(raw,dict) else '') or '').strip()
    numeric=bool(re.fullmatch(r'[-+]?[\d.,%]+',str(result['answer'])))
    if valid and (not numeric or (8<=len(quote)<=250 and re.search(r'\d',quote)
                    and any(quote in sources[s][1] for s in valid))):return result
    return dict(answer='',status='insufficient',rejected=result,missing=['requested source or verbatim numeric evidence'])
