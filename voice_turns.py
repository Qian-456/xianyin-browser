"""Call-local duplicate and stale event checks. Never store raw audio on disk."""
import re
import time


def normalized(text):
    return re.sub(r'[\W_]+','',text).casefold()


class TurnGuard:
    def __init__(self):
        self.finished = set()
        self.current = None
        self.question = ''
        self.until = 0
        self.reset_audio()

    def reset_audio(self):
        self.held = bytearray()
        self.compare = False

    def interrupt(self):
        if self.current:
            self.finished.add(self.current)
        self.current = None
        self.reset_audio()

    def accept(self,event):
        kind = event['type']
        rid = event.get('response_id') or (event.get('response') or {}).get('id')
        if rid and rid in self.finished:
            return False
        if kind=='response.created':
            if rid and rid==self.current:
                return False
            self.interrupt()
            self.current = rid
            self.compare = bool(self.question and time.monotonic()<self.until)
        elif rid and self.current and rid!=self.current:
            return False
        if kind=='response.done':
            if rid:
                self.finished.add(rid)
            self.current = None
        return True

    def flush(self,audio):
        self.compare = False
        if self.held:
            audio.play(bytes(self.held))
            self.held.clear()

    def play(self,audio,data):
        if self.compare and len(self.held)+len(data)<=240000:
            self.held.extend(data)
        else:
            self.flush(audio)
            audio.play(data)

    def delta(self,audio,text):
        if self.compare and not self.question.startswith(normalized(text)):
            self.flush(audio)

    def duplicate(self,audio,text):
        key = normalized(text)
        duplicate = self.compare and key==self.question
        if not duplicate:
            self.flush(audio)
            if len(key)>=4 and text.rstrip().endswith(('？','?')):
                self.question = key
                self.until = time.monotonic()+20
            elif key:
                self.question = ''
        self.reset_audio()
        return duplicate
