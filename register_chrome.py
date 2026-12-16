"""Register only the user's own unpacked extension."""
import json,sys,re
from pathlib import Path

def register(ext):
    import winreg
    key=r'Software\Google\Chrome\NativeMessagingHosts\org.xianyin.reader'
    root=Path(__file__).resolve().parent
    manifest=root/'chrome-host.local.json'
    launcher=root/'chrome-host.local.cmd'
    if ext=='--remove':
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as k:
            if winreg.QueryValue(k,None)!=str(manifest):raise SystemExit('Different host registered')
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)
        return
    if not re.fullmatch('[a-p]{32}',ext):raise SystemExit('Expected Chrome extension ID')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,key) as k:
        try:old=winreg.QueryValue(k,None)
        except FileNotFoundError:old=''
        if old and old!=str(manifest):raise SystemExit('Different host registered')
        launcher.write_text('@echo off\n"'+sys.executable+'" -B "%~dp0chrome_host.py"\n',encoding='mbcs')
        manifest.write_text(json.dumps(dict(name='org.xianyin.reader',description='XianYin reader',
            path=str(launcher),type='stdio',allowed_origins=['chrome-extension://'+ext+'/'])),encoding='utf-8')
        winreg.SetValueEx(k,'',0,winreg.REG_SZ,str(manifest))

if __name__=='__main__':register(sys.argv[1])
