"""Small typed boundary between a planner and read-only operations."""
from dataclasses import dataclass
import re
from compact_loop import clean

@dataclass(frozen=True)
class Capability:
    name:str
    aliases:tuple
    example:str
    pattern:str=''
    def enabled(self,goal):
        return not self.pattern or bool(re.search(self.pattern,goal,re.I))

GEO=r'\b(driv(?:e|ing)|nearby|directions|restaurants?|maps?|location|distance|route|miles?)\b|路线|附近|公里|地图|驾车'
REGISTRY=(
    Capability('search',('web_search','search_web'),'public keywords'),
    Capability('read',('open','open_link','read_page'),'numeric link id'),
    Capability('find',('find_in_page','find_text'),'keyword in observed pages'),
    Capability('links',('find_links','find_link'),'keyword in link labels or domains'),
    Capability('nearby',('near','maps','map_search','search_nearby'),'category near street address, city',GEO),
    Capability('drive',('directions','route','route_distance','driving_distance'),'origin|destination',GEO),
)
def describe(goal):
    return {c.name:c.example for c in REGISTRY if c.enabled(goal)}

def normalize(op,goal):
    method=clean(op.get('kind') or op.get('tool') or op.get('action') or '').casefold()
    cap=next((c for c in REGISTRY if c.enabled(goal) and method in (c.name,*c.aliases)),None)
    if not cap:raise ValueError('unknown tool; choose from available operations')
    value=op.get('value',op.get('query',op.get('id')))
    if cap.name=='drive' and isinstance(value,dict):
        value='|'.join(str(value.get(k,'')) for k in ('origin','destination'))
    if not isinstance(value,(str,int)) or not clean(value):raise ValueError(cap.name+' needs '+cap.example)
    value=clean(value)
    if cap.name=='read' and not re.fullmatch('[1-9][0-9]*',value):raise ValueError('choose a visible numeric link ID')
    if cap.name=='drive' and (value.count('|')!=1 or not all(map(str.strip,value.split('|')))):
        raise ValueError('drive needs origin|destination')
    return cap.name,value

def anchored(change,pages):
    """Reject unsupported numbers and proper links before accepting model progress."""
    refs=change.get('sources')
    if not isinstance(refs,list) or not refs or any(not isinstance(i,str) or i not in pages for i in refs):return False
    body=' '.join(' '.join(pages[i]) for i in refs).casefold()
    fact=clean(change.get('fact','')).casefold()
    if not fact:return False
    if any(u.rstrip('.,)') not in body for u in re.findall(r'https?://\S+',fact)):return False
    numbers=re.findall(r'\b\d+(?:\.\d+)?\b',fact)
    if any(not re.search(r'(?<!\d)'+re.escape(n)+r'(?!\d)',body) for n in numbers):return False
    words=set(re.findall(r'\w{3,}',fact))
    return bool(numbers) if not words else len(words & set(re.findall(r'\w{3,}',body)))>=0.55*len(words)

def merge_academic_sources(tools,record):
    """Join a catalogue row to a venue listing and an institutional profile."""
    row=record['record']
    meeting=next(((k,t) for k,(u,t) in tools.pages.items() if u.rstrip('/')==row['site'].rstrip('/') and
                  clean(row['title']).casefold() in clean(t).casefold()),None)
    if not meeting or not row['recommendations'] or not row['openreview']:return
    for k,(url,text) in tools.pages.items():
        if url not in row['institutional_links']:continue
        for person in row['authors']:
            name=clean(person).casefold()
            if len(name)<4 or name not in text[:350].casefold() or name not in meeting[1].casefold():continue
            if not any(word in text[:500].casefold() for word in row['affiliation_hints']):continue
            if not re.search(r'\b(professor|prof\.|faculty|research scientist|doctoral student)\b',text[:350],re.I):continue
            if not any(row['openreview']==u for o in tools.log['observations'] if o['id']==meeting[0] for u,_ in o.get('links',[])):continue
            return [
                ('Publication',row['title']+' — '+row['site'],[record['id'],meeting[0]]),
                ('Author and affiliation',person+' — '+text[:180]+' '+url,[meeting[0],k]),
                ('Forum',row['openreview'],[record['id'],meeting[0]]),
                ('Recommendations',', '.join(i+': '+s for i,s in row['recommendations'].items()),[record['id']])]
