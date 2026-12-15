"""Schedule independent research from tentative clues without certifying them."""
import re

IGNORE=set('the of for from with each and are all how any was when what this over than that data list check verify obtain search confirm identify access find extract information determine source'.split())

def words(text):
    return {w for w in re.findall(r'[^\W_]+',text.casefold()) if len(w)>2 and w not in IGNORE}

def clue(name,goal,body):
    want=words(name)
    if not want:return
    related=words(goal)
    best=0
    excerpt=None
    for k in range(0,len(body),128):
        text=body[k:k+200]
        hits=words(text)
        overlap=want&hits
        if not overlap or len(hits&(related|want))<2:continue
        if len(want)>2 and len(overlap)<2:continue
        score=3*len(overlap)+len(hits&related)
        if score>best:
            best=score;excerpt=text
    return excerpt

def update(leads,nodes,i,sid,pages,goal):
    if sid not in pages or i in leads or nodes[i].get('quote'):return
    text=clue(nodes[i]['name'],goal,pages[sid][1])
    if text:leads[i]=[sid,text]

def owners(nodes,i):
    # A confirmed prerequisite frees the next field to use its own allowance.
    roots=set()
    stack=[i];seen=set()
    while stack:
        j=stack.pop()
        if j in seen:continue
        seen.add(j)
        parents=[k for k in nodes[j]['after'] if not nodes[k].get('quote')]
        if parents:stack.extend(parents)
        else:roots.add(j)
    return roots

def queue(nodes,skip,leads,tries):
    available=[]
    for i,node in nodes.items():
        if i in skip or node.get('quote'):continue
        if not all(nodes[k].get('quote') or k in leads for k in node['after']):continue
        roots=owners(nodes,i)
        if any(tries.get(k,0)>=5 for k in roots):continue
        available.append(i)
    return sorted(available,key=lambda i:(i in leads,i))

def charge(nodes,tries,i):
    for root in owners(nodes,i):
        tries[root]=tries.get(root,0)+1
