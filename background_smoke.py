"""Run against an isolated, already-open, inactive synthetic Notepad fixture."""
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
import re
import sys


def main(source):
    if not __debug__:
        raise RuntimeError('Run without Python optimization')
    from desktop import native
    from desktop.service import QFileDialog
    source = Path(source).resolve(strict=True)
    assert source.parent.parent == Path(os.environ["TEMP"]).resolve()
    assert source.parent.name.startswith("xianyin-desktop-")
    assert re.fullmatch("XY-[0-9a-f]{12}[.]txt",source.name)
    base = b'ALPHA\r\nBRAVO\r\nDELTA'
    assert source.read_bytes()==base
    os.environ["XY_TEST_PROFILE"]="XYBackgroundFixture"
    from live_web import w,wait
    a=w.assistant
    d=a.desktop
    try:
        wait(500)
        with TemporaryDirectory() as tmp:
            d.db=Path(tmp)/'skills.sqlite'
            a.run('桌面 窗口')
            num, = [i for i,t in enumerate(d.targets,1) if t.name.startswith(source.name+' - ')
                    and t.background_ready()]
            a.run(f'桌面 绑定 {num}')
            t=d.target
            assert t.background_ready() and native.read_lines(t.hwnd)==['ALPHA','BRAVO','DELTA']
            def cmd(s):
                assert t.background_ready()
                start=perf_counter()
                a.entry.setText('桌面 后台 '+s)
                a.send()
                for _ in range(3000):
                    wait(10)
                    if not d.busy:
                        break
                assert not d.busy and t.background_ready()
                return round(1000*(perf_counter()-start))
            times={'混合':[],'学习':[],'纯视觉':[]}
            for i in range(5):
                modes = ['混合','纯视觉','学习']
                for j,mode in enumerate(modes[i%3:]+modes[:i%3]):
                    value = ('OMEGA','BRAVO')[(i+j)%2]
                    with patch.object(d,'confirm',return_value=True):
                        ms=cmd(mode+' 替换第2行为'+value)
                    r=d.last
                    assert r and r.status=='verified' and r.channel==("visual" if mode=="纯视觉" else "win32"), r
                    assert r.reused==(mode=='学习' and i>0)
                    assert native.read_lines(t.hwnd)==['ALPHA',value,'DELTA']
                    times[mode].append(ms)
                    print(mode,i,ms,'ms',r.reused,flush=True)
                    if i==0 and mode=='混合':
                        out=Path(tmp)/'copy.txt'
                        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(out),'')):
                            cmd('导出副本')
                        assert out.read_bytes()==base.replace(b'BRAVO',b'OMEGA')
            with patch.object(d,'confirm',return_value=True):
                cmd('混合 替换第2行为BRAVO')
            assert native.read_lines(t.hwnd)==['ALPHA','BRAVO','DELTA']
            assert source.read_bytes()==base
            print('median ms', {k:median(v) for k,v in times.items()},'copy, original and restoration verified')
    finally:
        w.shutdown()


if __name__=='__main__':
    if sys.argv[1:]==['--prepare']:
        import tempfile,uuid
        root=Path(tempfile.mkdtemp(prefix='xianyin-desktop-',dir=os.environ['TEMP']))
        doc=root/('XY-'+uuid.uuid4().hex[:12]+'.txt')
        doc.write_bytes(b'ALPHA\r\nBRAVO\r\nDELTA')
        print(doc)
    elif len(sys.argv)==3 and sys.argv[1]=='--fixture':
        main(sys.argv[2])
    else:
        raise SystemExit('Use --prepare or --fixture <synthetic file>')
