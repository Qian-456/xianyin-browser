"""Bounded price comparison and calendar arithmetic. No expressions or network."""
from datetime import date, timedelta
from decimal import Decimal
import re

HELP = ('本地计算。比价时按名称匹配已核实的各项金额，费用用正数，优惠用负数，'
        '格式「比价 甲=29+3-2;乙=26+5」，可加「上限30」作最后一项。'
        '日期格式「日期 2027-01-01 +7」或「间隔 2027-01-01 2027-01-08」。'
        '只用用户或已获准页面提供的数据，缺项先询问，不假设费用为零。')

def calculate(command):
    if not isinstance(command,str) or len(command)>400:
        return dict(status='invalid_arguments',hint=HELP)
    try:
        op,rest=command.strip().split(maxsplit=1)
        if op in ('日期','间隔'):
            start,other=rest.split()
            start=date.fromisoformat(start)
            if op=='间隔':
                return dict(status='ok',days=(date.fromisoformat(other)-start).days)
            if not re.fullmatch(r'[+-]?\d{1,5}',other):raise ValueError
            return dict(status='ok',date=(start+timedelta(days=int(other))).isoformat())
        if op!='比价':raise ValueError
        amount=r'[0-9]{1,9}(?:\.[0-9]{1,2})?'
        parts=re.split('[;；]',rest)
        limit=None
        if parts[-1].strip().startswith('上限'):
            value=parts.pop().strip()[2:].strip()
            if not re.fullmatch(amount,value):raise ValueError
            limit=Decimal(value)
        if not 1<=len(parts)<=12:raise ValueError
        totals={}
        for part in parts:
            name,expr=map(str.strip,part.split('='))
            expr=expr.replace(' ','')
            if not name or len(name)>48 or name in totals:raise ValueError
            if not re.fullmatch(amount+r'(?:[+-]'+amount+r'){0,11}',expr):raise ValueError
            value=sum(Decimal(v) for v in re.findall('[+-]?'+amount,expr))
            if value<0:raise ValueError
            totals[name]=value
        rows=[dict(name=n,total=f'{v:.2f}') for n,v in sorted(totals.items(),key=lambda x:x[1])
              if limit is None or v<=limit]
        return dict(status='ok',ranked=rows,excluded=len(totals)-len(rows))
    except (ValueError,OverflowError):
        return dict(status='invalid_arguments',hint=HELP)

def describe(result):
    if 'hint' in result:return result['hint']
    if 'date' in result:return result['date']
    if 'days' in result:return str(result['days'])+' 天'
    return '，'.join(x['name']+' '+x['total']+' 元' for x in result['ranked']) or '没有符合预算的项目。'
