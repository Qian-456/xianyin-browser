"""Opt-in Windows foreground test. Never target an existing user document."""
import hashlib
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
from tempfile import mkdtemp
import time
import uuid
from unittest.mock import patch


def main():
    if not __debug__:
        raise RuntimeError("Run without Python optimization")
    from desktop import native, visual
    os.environ["XY_TEST_PROFILE"] = "XYDesktopSynthetic"
    from live_web import w, wait
    root = Path(mkdtemp(prefix="xianyin-desktop-"))
    source = root/'source.txt'
    source.write_bytes(b'ALPHA\r\nBRAVO\r\nDELTA')
    original = hashlib.sha256(source.read_bytes()).digest()
    output = root/('XY-'+uuid.uuid4().hex[:12]+'.txt')
    shutil.copyfile(source,output)
    assistant = w.assistant
    service = assistant.desktop
    service.db = root/'skills.sqlite'
    try:
        # Separate model initialization from interactive tests.
        start = time.monotonic()
        visual._recognizer()
        print('OCR init ms',round(1000*(time.monotonic()-start)),flush=True)
        wait(500)
        subprocess.Popen(["notepad.exe",str(output)])
        for _ in range(60):
            wait(150)
            matches = [h for h in native.windows() if native.cls(h)=='Notepad'
                       and output.stem in native.title(h)]
            if len(matches)==1:
                break
        assert len(matches)==1, "test document unavailable"
        hwnd, = matches
        wait(600)
        for _ in range(6):
            assert output.stem in native.title(hwnd)
            native.u.ShowWindow(hwnd,9)
            native.u.SetForegroundWindow(hwnd)
            wait(180)
            assistant.run("桌面 窗口")
            print("binding",native.u.IsIconic(hwnd),len(service.targets),native.u.GetForegroundWindow()==hwnd,flush=True)
            if any(t.hwnd==hwnd for t in service.targets):
                break
            wait(350)
        number, = [i for i,t in enumerate(service.targets,1) if t.hwnd==hwnd]
        assistant.run(f"桌面 绑定 {number}")
        t = service.target
        assert t and output.stem in t.name,assistant.log.toPlainText()[-90:]
        t.activate()
        wait(350)
        assert t.foreground(), ("focus",t.valid(),native.cls(native.u.GetForegroundWindow()))
        results = {}
        failures = []
        count = 0
        for i in range(5):
            for mode in ["混合","纯视觉","学习"]:
                assert output.stem in native.title(hwnd)
                if not t.foreground():
                    native.u.ShowWindow(hwnd,9)
                    t.activate()
                    wait(500)
                assert t.foreground(), "foreground changed"
                value = ("OMEGA","BRAVO")[count%2]
                count += 1
                command = f"桌面 {mode} 替换第2行为{value}"
                start = time.monotonic()
                with patch.object(service,"confirm",return_value=True):
                    assistant.entry.setText(command)
                    assistant.send()
                for _ in range(300):
                    wait(50)
                    if not service.busy:
                        break
                result = service.last
                assert result, assistant.log.toPlainText()[-100:]
                actual = native.read_lines(hwnd)
                elapsed = round(1000*(time.monotonic()-start))
                print(mode,i,result.status,result.channel,result.reused,elapsed,result.events,flush=True)
                if result.status=="blocked":
                    failures.append((mode,i))
                    count -= 1
                    continue
                assert result.status=="verified" and actual==["ALPHA",value,"DELTA"]
                assert result.reused==(mode=="学习" and bool(results.get(mode)))
                assert result.channel==("visual" if mode=="纯视觉" else "win32")
                results.setdefault(mode,[]).append(elapsed)
        assert t.foreground() and output.stem in native.title(hwnd)
        visual._editor(hwnd)
        visual._send([visual._key(17),visual._key(83),visual._key(83,2),visual._key(17,2)])
        wait(900)
        assert output.read_text(encoding="utf-8-sig").splitlines()==actual
        assert hashlib.sha256(source.read_bytes()).digest()==original
        print('saved copy, original intact', {k:statistics.median(v) for k,v in results.items()})
        if t.foreground() and output.stem in native.title(hwnd):
            visual._send([visual._key(17),visual._key(87),visual._key(87,2),visual._key(17,2)])
        assert not failures, failures
    finally:
        w.shutdown()


if __name__=="__main__" and sys.argv[1:]==["--run"]:
    main()
