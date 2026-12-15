"""Opt-in Windows viewer smoke checks. Match only our unique fixture marker."""
import os
from pathlib import Path
import subprocess
import time
from tempfile import mkdtemp
import uuid
import zipfile
import sys
from desktop import native,workbook

def fixture(root):
    from PIL import Image
    tag='XYTrial-'+uuid.uuid4().hex[:8]
    src=workbook.create_sample(root/(tag+'.csv'))
    workbook.csv_report(src,root/(tag+'.ods'),'地区','金额','100')
    (root/(tag+'.md')).write_text('# '+tag+'\n\n## 核对\n- [x] 导入 CSV\n- [ ] 核对总额\n\n**金额** 423.50\n',encoding='utf8')
    Image.new('RGB',(480,240),'teal').save(root/(tag+'.png'))
    with zipfile.ZipFile(root/(tag+'.zip'),'x',zipfile.ZIP_DEFLATED) as z:
        for ext in ('.md','.png','.csv','.ods'):
            z.write(root/(tag+ext),tag+ext)
    (root/(tag+'.html')).write_text('<!doctype html><meta charset="utf-8"><title>Local</title>'
        '<h1>本地筛选自检</h1><output></output><script>'
        'const rows=[120.50,49.90,203,100,-15].filter(n=>n>=100).sort((a,b)=>b-a);'
        'const amount=rows.reduce((s,n)=>s+n,0);document.querySelector("output").textContent=amount;'
        'if(amount===423.5 && rows.length===3 && rows[0]===203)document.title="OK-'+tag+'";</script>',encoding='utf8')
    return tag


def launch(exe,path,tag):
    if not exe.is_file():
        return 'missing'
    start=time.monotonic()
    p=subprocess.Popen([str(exe),str(path)],cwd=path.parent,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    while time.monotonic()-start<15:
        for h in native.windows():
            # Only retain a match on a random title, no screenshots or application data.
            if tag in native.title(h) and (not exe.name.lower()=='et.exe' or native.cls(h)=='XLMAIN'):
                return ('window',native.cls(h),round((time.monotonic()-start)*1000))
        time.sleep(.25)
    return ('no_title_match',p.poll())


def viewers(root,tag,apps):
    pf=Path(os.environ['ProgramFiles(x86)'])
    ks=pf/'Kingsoft/kingsoft antivirus/vipapp/kfastpic'
    wps=pf/'Kingsoft Office Software/WPS Office'
    et=max((p for p in wps.glob('*/office6/et.exe') if p.with_name('wps.exe').is_file()),
           key=lambda x:tuple(map(int,x.parents[1].name.split('.'))),default=wps/'et.exe')
    options={
        'zip':(pf/'360/360zip/360zip.exe','.zip'),
        'markdown':(pf/'MarkLiteUM/MarkLite.exe','.md'),
        'picture':(ks/'fastpic.exe','.png'),
        'wps':(et,'.csv'),
        '360':(Path(os.environ['APPDATA'])/'secoresdk/360se6/Application/360se.exe','.html')}
    for name in apps:
        exe,ext=options[name]
        marker='OK-'+tag if name=='360' else tag+ext
        if name=='zip':
            marker=tag+' - 360压缩'
        print(name,launch(exe,root/(tag+ext),marker),flush=True)


if __name__=='__main__' and sys.argv[1:2]==['--run']:
    root=Path(mkdtemp(prefix='xianyin-viewers-'))
    tag=fixture(root)
    viewers(root,tag,sys.argv[2:])
