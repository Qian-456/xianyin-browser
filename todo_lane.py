"""Advisory checklist for one task. Only the foreground may verify completion."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Ticket:
    task: str
    revision: int
    tab: int

class TodoLane:
    def __init__(self):
        self.ticket = None
        self.pending = ()
        self.done = set()
        self.version = 0

    def reset(self, ticket):
        self.version += 1
        self.ticket = ticket
        self.pending = ()
        self.done.clear()

    def request(self):
        self.version += 1
        return (self.ticket, self.version)

    def verified(self, ticket, step):
        if ticket is None or ticket != self.ticket:
            return False
        self.done.add(step)
        self.pending = tuple(i for i in self.pending if i != step)
        return True

    def merge(self, token, steps, allowed):
        if self.ticket is None or token != (self.ticket,self.version):
            return False
        self.version += 1
        if not isinstance(steps,list) or not all(isinstance(s,str) and s in allowed for s in steps):
            return False
        self.pending = tuple(dict.fromkeys(s for s in steps if s not in self.done))
        return True
