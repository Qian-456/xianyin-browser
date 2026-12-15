"""Read-only public catalogue and map adapters. No training IDs or expected answers."""
import re,json,hashlib,urllib.request
from pathlib import Path
from urllib.parse import urlencode,urlsplit
from compact_loop import NoRedirect,terms,clean

def paper_index(root,venue,year):
    venue=venue.lower()
    if venue not in ('iclr','neurips','icml','cvpr','acl','emnlp') or not re.fullmatch(r'20\d\d',year):
        raise ValueError('unknown venue or year')
    name=venue+year+'.json'
    url='https://raw.githubusercontent.com/papercopilot/paperlists/main/'+venue+'/'+name
    path=Path(root)/'private-catalog'/name
    if not path.exists():
        with urllib.request.build_opener(NoRedirect).open(url,timeout=35) as res:
            raw=res.read(100_000_000)
        records=json.loads(raw)
        if not isinstance(records,list):raise ValueError('invalid catalogue')
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(raw)
    raw=path.read_bytes()
    return url,hashlib.sha256(raw).hexdigest(),json.loads(raw)

def papers(records,goal):
    """Rank accepted papers by distinct title/abstract matches and institution, never by score."""
    query=terms(goal)-set('the and that for with who from their has this are paper papers author research model models give each link name accepted university'.split())
    query-=set('find given provide such currently current there such researcher related description received affiliated affiliation final position obtained was also which include should any page recommender recommended recommendation ratings reviewer'.split())
    ranked=[]
    for p in records:
        if p.get('track')!='main' or not re.fullmatch(r'Poster|Oral|Spotlight|Top-[\d.]+%|Accept.*',p.get('status',''),re.I):continue
        title=terms(p.get('title',''))
        text=terms(p.get('abstract',''))
        aff=terms(p.get('aff',''))
        topics=query & (title|text)
        if not topics:continue
        people=str(p.get('author','')).split(';')
        ids=str(p.get('reviewers','')).split(';')
        scores=str(p.get('recommendation','')).split(';')
        ratings=dict(zip(ids,scores)) if len(ids)==len(scores)==len(set(ids)) and all(ids) and all(scores) else {}
        rank=8*len(query&aff)+len(query&title)+2*len(topics)
        record={k:p.get(k,'') for k in ['title','site','openreview','status','track']}
        homes=[s for s in str(p.get('homepage','')).split(';') if s.startswith('https://') and terms(urlsplit(s).hostname or '')&query]
        record.update(authors=people,topics=sorted(topics),affiliation_hints=sorted(query&aff),institutional_links=homes,
                      recommendations=ratings,abstract=p.get('abstract','')[:460])
        ranked.append((rank,record))
    return [item for _,item in sorted(ranked,key=lambda item:-item[0])[:4]]

def map_url(kind,value):
    if not value or len(value)>350 or re.search(r'https?://|@|password|token=|[<>]',value,re.I):
        raise ValueError('public location needed')
    if kind=='nearby':
        return 'https://www.google.com/maps/search/?'+urlencode(dict(api=1,query=value))
    if kind!='drive':raise ValueError('invalid tool')
    origin,destination=map(str.strip,value.split('|'))
    if not origin or not destination or origin.casefold()==destination.casefold():raise ValueError('distinct endpoints needed')
    return 'https://www.google.com/maps/dir/?'+urlencode(dict(api=1,origin=origin,destination=destination,travelmode='driving'))

def miles(value,unit):
    scale={'km':1/1.609344,'m':1/1609.344,'ft':1/5280,'mile':1,'miles':1,'mi':1}
    return float(value)*scale[unit.lower()]

def route_limit(text):
    m=re.search(r'\b(?:within|at most|no more than)\s+(?:(?:a|one|an)\s+|(\d+(?:\.\d+)?)\s*)(mi(?:les?)?|km|m|ft)\b',text,re.I)
    return miles(m[1] or 1,m[2]) if m else None

def route_miles(text):
    # Distances only from a directions summary containing both travel time and distance.
    hits=re.findall(r'\b\d+\s*(?:min(?:utes?)?|hr)\b[^\d]{0,24}(\d+(?:\.\d+)?)\s*(mi(?:les?)?|km|ft|m)\b',text,re.I)
    return [miles(v,unit) for v,unit in hits]

def is_challenge(url):
    return bool(re.search(r'/(challenge|captcha|verify-human)(?:/|$)',urlsplit(url).path,re.I))

def supported_urls(tools):
    links=set()
    for url,body in tools.pages.values():
        if is_challenge(url):continue
        links.add(url)
        links.update(re.findall(r'https://[^\s<>"\\]+',body))
    for obs in tools.log['observations']:
        if obs['action']=='read' and obs['result'].get('status')=='loaded':
            links.update(u for u,label in obs.get('links',[]) if not is_challenge(u))
    return links

def check_answer(result,tools):
    answer=str(result.get('answer') or '')
    urls={s.rstrip('.,);]') for s in re.findall(r'https?://[^\s<>"]+',answer)}
    invalid=sorted(urls-supported_urls(tools))
    problems=[]
    if invalid:problems.append('unobserved URL')
    if not answer.strip():problems.append('empty')
    if re.search(r'\bdriving distance\b',tools.goal,re.I):
        if not any(o['result'].get('driving_miles') for o in tools.log['observations']):
            problems.append('no route distance evidence')
        for u in urls:
            if '/maps/place/' in u and not any(o['action']=='drive' and o['result'].get('driving_miles')
                    and o.get('destination_url')==u and (route_limit(tools.goal) is None or min(o['result']['driving_miles'])<=route_limit(tools.goal))
                    for o in tools.log['observations']):
                problems.append('route endpoints not matched to place')
                break
    if re.search(r'reviewer|recommendation rating',tools.goal,re.I):
        records=[o['result']['record'] for o in tools.log['observations'] if o['action']=='catalog']
        if not any(x['openreview'] in answer and x['recommendations'] and all(
                re.search(re.escape(i)+r'[^\d\n]{0,35}'+re.escape(v)+r'\b',answer,re.I)
                for i,v in x['recommendations'].items()) for x in records):
            problems.append('missing matched review data')
    result['unverified_urls']=invalid
    if problems:
        result.update(rejected_draft=answer,answer='',status='insufficient',checks=problems)
    return result
