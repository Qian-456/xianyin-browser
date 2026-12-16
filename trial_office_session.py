"""Exercise an existing, synthetic document from another CLI process."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

from desktop.office_worker import com_document


def client(root,b,f,args):
    ops = [dict(op='write',range='B2',values=json.dumps([[i]])) if f=='sheet'
           else dict(op='text',shape='Headline',text=str(i)) for i in [35,42,61]]
    result = subprocess.run([sys.argv[4] if b=='libreoffice' else sys.executable,'-E','-B','xy.py','office','session','--root',str(root),
                             '--backend',b,*args],input=''.join(json.dumps(x)+'\n' for x in ops),
                             text=True,capture_output=True,timeout=45)
    print(b,f,result.stdout[:1200],result.stderr[-300:],flush=True)
    rows=[json.loads(line) for line in result.stdout.splitlines()]
    assert result.returncode==0 and len(rows)==5
    assert all(row.get('status')=='verified' for row in rows[1:4])


def run_uno(root,pipe):
    import uno
    ctx = uno.getComponentContext()
    r = ctx.ServiceManager.createInstanceWithContext('com.sun.star.bridge.UnoUrlResolver',ctx)
    for _ in range(200):
        try:
            remote = r.resolve('uno:pipe,name='+pipe+';urp;StarOffice.ComponentContext')
            break
        except Exception:
            time.sleep(.1)
    desk = remote.ServiceManager.createInstanceWithContext('com.sun.star.frame.Desktop',remote)
    for _ in range(200):
        if desk.getComponents().hasElements():
            it=desk.getComponents().createEnumeration()
            urls=[]
            while it.hasMoreElements():
                urls.append(it.nextElement().getURL())
            if all((root/name).as_uri() in urls for name in ['data.xlsx','deck.pptx']):
                break
        time.sleep(.1)
    else:
        raise TimeoutError('fixture windows unavailable')
    try:
        for f in ['sheet','ppt']:
            client(root,'libreoffice',f,['--pipe',pipe])
    finally:
        it=desk.getComponents().createEnumeration()
        docs=[]
        while it.hasMoreElements():
            docs.append(it.nextElement())
        for doc in docs:
            if doc.getURL() in urls:
                doc.dispose()
        desk.terminate()


if __name__=='__main__':
    if sys.argv[1]=='uno':
        run_uno(Path(sys.argv[2]),sys.argv[3])
    else:
        from trial_native import fixture
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root=Path(tmp).resolve()
            fixture(root)
            for b in sys.argv[1:]:
                if b=='libreoffice':
                    folder=Path(os.environ['ProgramFiles'])/'LibreOffice/program'
                    pipe='xy'+uuid.uuid4().hex
                    proc=subprocess.Popen([str(folder/'soffice.com'),'-env:UserInstallation='+(root/'profile').as_uri(),
                        '--norestore','--nologo','--nofirststartwizard',
                        '--accept=pipe,name='+pipe+';urp;StarOffice.ComponentContext',str(root/'data.xlsx'),str(root/'deck.pptx')])
                    subprocess.run([str(folder/'python.exe'),'-B',__file__,'uno',str(root),pipe,sys.executable],check=True)
                    proc.wait(15)
                else:
                    for f,name in [('sheet','data.xlsx'),('ppt','deck.pptx')]:
                        path=root/('XY'+uuid.uuid4().hex[:12]+Path(name).suffix)
                        path.write_bytes((root/name).read_bytes())
                        with com_document(f,path,False,b,True) as (doc,version):
                            time.sleep(1)
                            client(root,b,f,[])
