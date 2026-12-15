"""Bounded, serialized UIA worker. Reuse imports only, never reuse a match."""
import atexit
import json
from pathlib import Path
from queue import Queue,Empty
import subprocess
import sys
from threading import Lock,Thread,Timer
import time
from . import costs


def drain(stream,results):
    try:
        for line in stream:
            results.put(json.loads(line))
    except (ValueError,OSError):
        pass
    finally:
        results.put((['provider'],{}))


class Worker:
    def __init__(self):
        self.lock = Lock()
        self.proc = self.timer = None

    def drop(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        p,self.proc = self.proc,None
        if p:
            if p.poll() is None:
                p.kill()
            p.wait()
            p.stdin.close()
            self.reader.join(timeout=.5)
            p.stdout.close()

    def close(self,token=None):
        with self.lock:
            if token is None or token is self.ticket:
                self.drop()

    def request(self,args,stop,timeout=8):
        with self.lock:
            if stop():
                return ['stopped']
            self.ticket = object()
            if self.timer:
                self.timer.cancel()
            if not self.proc or self.proc.poll() is not None:
                self.drop()
                with costs.step('start_worker',tool=False):
                    self.proc = subprocess.Popen([sys.executable,'-B','-m','desktop.feature_probe'],
                        cwd=Path(__file__).resolve().parents[1],stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
                    self.results = Queue()
                    self.reader = Thread(target=drain,args=(self.proc.stdout,self.results),daemon=True)
                    self.reader.start()
            deadline = time.monotonic()+timeout
            try:
                self.proc.stdin.write(json.dumps(args).encode('ascii')+b'\n')
                self.proc.stdin.flush()
                while not stop() and time.monotonic()<deadline:
                    try:
                        result,meta = self.results.get(timeout=.06)
                        op = costs.current.get()
                        if op:
                            op.row.update(meta)
                    except Empty:
                        continue
                    if result[0]=='provider':
                        self.drop()
                    else:
                        self.timer = Timer(45,self.close,args=(self.ticket,))
                        self.timer.daemon = True
                        self.timer.start()
                    return result
            except OSError:
                self.drop()
                return ['provider']
            self.drop()
            return ['stopped' if stop() else 'timeout']


worker = Worker()
atexit.register(worker.close)
