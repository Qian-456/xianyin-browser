"""BU V1 fixed train split. Private traces, synthetic forms only, no external writes."""
from channel import Channel
import sys,os,time,json,re,datetime,ipaddress,socket,unicodedata
from urllib.parse import urlsplit,quote_plus,urljoin
from playwright.sync_api import sync_playwright
from pathlib import Path
order=[g*15+j for j in range(15) for g in range(5)]
base='https://browser-use.github.io/stress-tests/challenges/'
def now():return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def norm(s):return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',str(s)).strip().casefold()).strip(' .')
def allowed(u):
    x=urlsplit(u)
    if x.scheme!='https' or not x.hostname or x.username or x.password or x.port not in [443,None]:return False
    if re.search(r'logout|unsubscribe|checkout|delete|purchase|order/confirm',u,re.I):return False
    try:return all(ipaddress.ip_address(e[4][0]).is_global for e in socket.getaddrinfo(x.hostname,443))
    except Exception:return False
def guard(route):
    r=route.request
    if r.resource_type in ('image','media','font') or r.method not in ('GET','HEAD'):return route.abort()
    if r.is_navigation_request() and not allowed(r.url):return route.abort()
    return route.continue_()
def visit(page,url):
    if not allowed(url):return 'restricted'
    try:
        r=page.goto(url,wait_until='domcontentloaded',timeout=10500)
        page.wait_for_timeout(420)
        return str(r.status) if r else 'no_response'
    except Exception as e:return type(e).__name__
