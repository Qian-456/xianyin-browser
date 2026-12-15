import re,sys,hashlib,urllib.request,zipfile,json,os,tempfile
from pathlib import Path
def resolve(t):
    if not t.startswith('下载'):return
    m=re.search(r'(?:github\.com/|仓库\s*)([\w-]+)/([\w.-]+)',t,re.I)
    if m:
        org,repo=m.groups();repo=repo.removesuffix('.git')
        if repo.strip('.') and org.isascii() and repo.isascii():return f'https://codeload.github.com/{org}/{repo}/zip/HEAD',f'{org}-{repo}.zip'
    m=re.search(r'joss\.(\d{5})\b',t,re.I)
    if m:return 'https://joss.theoj.org/papers/10.21105/joss.'+m[1]+'.pdf','joss.'+m[1]+'.pdf'
    m=re.search(r'arxiv(?:\.org/(?:abs|pdf)/|[ :：]+)(\d{4}\.\d{4,5}(?:v\d+)?)',t,re.I)
    if m:return 'https://arxiv.org/pdf/'+m[1],m[1]+'.pdf'

class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        from urllib.parse import urlsplit
        u=urlsplit(newurl)
        if u.scheme!='https' or u.hostname not in ['joss.theoj.org','www.theoj.org','theoj.org','arxiv.org','codeload.github.com','raw.githubusercontent.com']:raise ValueError('redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def download(t):
    url,name=resolve(t)
    folder=Path(__file__).resolve().parent/'output'/('pdf' if name.endswith('pdf') else 'repos')
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:tmp=Path(f.name)
    try:
        with urllib.request.build_opener(Redirect()).open(url,timeout=32) as res, tmp.open('wb') as out:
            while chunk:=res.read(131072):
                if out.tell()+len(chunk)>80*1024**2:raise ValueError('size')
                out.write(chunk)
        if name.endswith('zip'):
            with zipfile.ZipFile(tmp) as z:
                if not z.namelist() or sum(i.file_size for i in z.infolist())>300*1024**2 or z.testzip():raise ValueError('zip')
        else:
            data=tmp.read_bytes()
            if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-4096:]:raise ValueError('pdf')
        digest=hashlib.sha256(tmp.read_bytes()).hexdigest()
        path=folder/name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()!=digest:path=folder/(digest[:16]+'-'+name)
        if not path.exists():tmp.rename(path)
        return dict(path=str(path),sha=digest,size=path.stat().st_size)
    finally:tmp.unlink(missing_ok=True)
if __name__=='__main__':
    try:print(json.dumps(download(json.load(sys.stdin))))
    except Exception as e:print(json.dumps(dict(error=str(e)[:120])))

