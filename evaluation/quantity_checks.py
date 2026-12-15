"""Conservative local checks for chart intervals and explicitly scaled outputs."""
import re
from decimal import Decimal

NUM=r'\d+(?:\.\d+)?'
YEAR=r'(?:1[6-9]|20|21)\d\d'
SCALES={'hundred':100,'thousand':1000,'million':10**6,'billion':10**9}

def series(text):
    # Accessible chart text sometimes flattens two complete, parallel axes.
    pattern=rf'(?<!\d)((?:{YEAR}\s+){{2,30}})((?:{NUM}\s*%\s*){{2,30}})'
    for m in re.finditer(pattern,text):
        years=list(map(int,m[1].split()))
        values=list(map(Decimal,re.findall(NUM,m[2])))
        if len(years)!=len(values) or years!=sorted(set(years)):continue
        if re.search(rf'{YEAR}\s+$',text[:m.start()]) or re.match(rf'{NUM}%',text[m.end():]):continue
        yield list(zip(years,values)),m[0].strip()

def interval(goal,pages):
    if not re.search(r'\b(?:years|year span)\b',goal,re.I):return
    if re.search(r'\b(?:relative|annualized|compound|per year)\b',goal,re.I):return
    change=re.search(rf'\b(chang\w*|increas\w*|decreas\w*|ris\w*|fall\w*|drop\w*|grew|rose)\s+(?:by\s+)?({NUM})\s*(?:%|percentage points)',goal,re.I)
    start=re.search(rf'\b(?:from|starting (?:at|point of)|initial(?:ly)?(?: at)?)\s+({NUM})\s*%',goal,re.I)
    if not change or not start:return
    direction=change[1].lower()
    sign=0 if direction.startswith('chang') else -1 if direction.startswith(('decr','fall','drop')) else 1
    matches=[]
    for sid,(_,body) in pages.items():
        for data,quote in series(body):
            for i,(a,x) in enumerate(data):
                if x!=Decimal(start[1]):continue
                for b,y in data[i+1:]:
                    if abs(y-x)==Decimal(change[2]) and (not sign or (y-x)*sign>0):
                        matches.append(dict(answer=str(b-a),support=[sid],work=f'{a}: {x}% → {b}: {y}%, {b}-{a}={b-a}',evidence=quote,method='chart_interval'))
    if len(matches)==1:return matches[0]

def early_interval(goal,spec,pages):
    """Only one requested duration, one named source and an unambiguous chart."""
    if not spec or not re.search(r'\bhow (?:long|many years)\b',goal,re.I):return
    if goal.count('?')>1 or re.search(r'\b(?:and|also|compare|explain|include|provide|list|cite|why|which year|respectively|before|after|between|since)\b',goal,re.I):return
    if len(re.findall(r'\d+(?:\.\d+)?',goal))!=2:return
    if len(re.findall(r'\d+(?:\.\d+)?\s*(?:%|percentage points)',goal,re.I))!=2:return
    selected={s:p for s,p in pages.items() if spec.matches(p[0])}
    if sum(1 for _,t in selected.values() for _ in series(t))!=1:return
    calc=interval(goal,selected)
    if not calc:return
    url,body=selected[calc['support'][0]]
    start=body.index(calc['evidence'])
    context=body[max(0,start-350):start+len(calc['evidence'])+180].lower()
    subject=re.sub(r'^according to [^,]+,\s*','',goal.lower())
    ignore=set('what how long many years take took number year from with when change changed changes percentage percent points decrease increase starting point initial value rate did that were this have does'.split())
    keywords=set(re.findall(r'[a-z]{4,}',subject))-ignore
    if len(keywords)<2 or not keywords.issubset(set(re.findall(r'[a-z]{4,}',context))):return
    return dict(**calc,calculation=calc,source_url=url,missing=[],status='candidate')

def scaled(goal,result,pages):
    m=re.search(r'\b(?:how many|in|expressed in)\s+(hundred|thousand|million|billion)s?\s+(?:of\s+)?([a-z]+)\b',goal,re.I)
    if not m or not result.get('support') or result.get('missing'):return
    if not all(isinstance(s,str) and s in pages for s in result['support']):return
    scale=SCALES[m[1].lower()]
    unit=m[2].lower().rstrip('s')
    raw=str(result.get('answer','')).strip()
    if len(raw)>20 or not re.fullmatch(NUM,raw) or not unit:return
    if not re.search(rf'\bnearest\s+(?:{scale}|{m[1]})\s+{unit}s?\b',goal.replace(',',''),re.I):return
    if Decimal(raw)%scale:return
    work=str(result.get('work','')).replace(',','')
    # Require a base-unit statement, never divide an already scaled answer.
    symbol={'hour':'h','kilometer':'km','metre':'m','second':'s','kilogram':'kg'}.get(unit,unit)
    base=rf'(?:{unit}s?|{symbol})\b'
    explicit=re.search(rf'\b{re.escape(raw)}\s*{base}',work,re.I)
    rounded=re.search(rf'\b({NUM})\s*{base}\W+round\w*\s+to\s+(?:the\s+)?nearest\s+{scale}\s*(?:→|=|:|is)\s*{re.escape(raw)}\b',work,re.I)
    if not explicit and not (rounded and abs(Decimal(rounded[1])-Decimal(raw))<Decimal(scale)/2):return
    if re.search(rf'\b{re.escape(raw)}\s+{m[1]}\b',work,re.I):return
    return dict(answer=str(Decimal(raw)/scale),support=result['support'],method='unit_scale',
                work=f'{raw} {unit}s / {scale} per {m[1]} {unit}s')

def checked(goal,result,pages):
    correction=interval(goal,pages) or scaled(goal,result,pages)
    if not correction:return result
    return dict(answer=correction['answer'],support=correction['support'],work=correction['work'],
                calculation=correction,original=result,missing=[],status='candidate')
