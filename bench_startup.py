"""Run with the product interpreter; same isolated fixture in every fresh process."""
import json, os, subprocess, sys, time, tempfile, zipfile
from pathlib import Path


def measure():
    t0=time.perf_counter()
    import ctypes as c
    from PySide6.QtCore import QTimer,QStandardPaths
    QStandardPaths.setTestModeEnabled(True)
    from live_web import w,wait
    try:
        done=[]
        w.web.loadFinished.connect(done.append)
        for _ in range(900):
            wait(15)
            if done: break
        assert done and done[-1]
        ready=time.perf_counter()
        assert w.web.url().isLocalFile()
        assert w.assistant.remember.isChecked() is False
        class Memory(c.Structure):
            _fields_=[('cb',c.c_ulong),('faults',c.c_ulong)]+[(name,c.c_size_t) for name in
                'peak rss q1 q2 q3 q4 commit peakcommit private'.split()]
        def rss():
            m=Memory()
            assert c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1),c.byref(m),c.sizeof(m))
            return round(m.rss/1048576,1),round(m.private/1048576,1)
        wait(200)
        before=rss()
        ticks=[]
        timer=QTimer()
        timer.timeout.connect(lambda:ticks.append(time.perf_counter()))
        timer.start(10)
        wait(510)
        timer.stop()
        assert len(ticks)>4
        text="1234567890"*100
        start=time.perf_counter()
        for i in range(100):
            w.assistant.entry.setText(text[:450]+str(i))
        typing=time.perf_counter()-start
        loaded=[k for k in ('cv2','rapidocr_onnxruntime','langgraph','desktop.office','desktop.workbook','desktop.browser_trial') if k in sys.modules]
        print(json.dumps(dict(ready_ms=round((ready-t0)*1000),rss_mib=before[0],private_mib=before[1],
              tick_max_ms=round(max(y-x for x,y in zip(ticks,ticks[1:]))*1000,1),
              set100_ms=round(typing*1000,1),loaded=loaded)),flush=True)
    finally:
        w.shutdown()


def main(refs, rounds=3):
    root=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as tmp:
        paths={}
        for i,ref in enumerate(refs):
            dest=Path(tmp)/str(i)
            dest.mkdir()
            if ref=='work':
                import shutil
                for pat in ('*.py','*.html','*.js','*.qss','desktop/*.py'):
                    for p in root.glob(pat):
                        out=dest/p.relative_to(root)
                        out.parent.mkdir(exist_ok=True)
                        shutil.copyfile(p,out)
            else:
                archive=dest/'src.zip'
                subprocess.run(['git','archive','-o',str(archive),ref],cwd=root,check=True)
                with zipfile.ZipFile(archive) as z:
                    z.extractall(dest)
            paths[ref]=dest
        for j in range(rounds):
            for ref in (refs if not j%2 else refs[::-1]):
                env=dict(os.environ,XY_TEST_PROFILE='XYStartupFixture',PYTHONUTF8='1')
                proc=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--child'],
                    env=env,cwd=paths[ref],text=True,encoding='utf8',capture_output=True,timeout=100)
                if proc.returncode:
                    raise RuntimeError(proc.stderr[-600:])
                print(ref,j,proc.stdout.strip().splitlines()[-1],flush=True)

if __name__=='__main__':
    if sys.argv[1:]==['--child']:
        sys.path[0]=os.getcwd()
        measure()
    else:
        main(sys.argv[1:] or ['235907c','a4b524d','work'])
