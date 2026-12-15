"""Speculative hints only. No tool handles, navigation, or writes."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Scope:
    task: int
    tab: int
    target: str
    revision: int

class Overlap:
    def __init__(self):
        self.epoch = 0
        self.cancel = None
        self.scope = self.value = None

    def invalidate(self):
        self.epoch += 1
        cancel, self.cancel = self.cancel, None
        self.scope = self.value = None
        if cancel:
            cancel()

    def start(self, scope, request):
        self.invalidate()
        self.scope = scope
        epoch = self.epoch
        def accept(value):
            if epoch == self.epoch and self.scope == scope:
                self.value = value
                self.cancel = None
        cancel = request(accept)
        if epoch == self.epoch and self.value is None:
            self.cancel = cancel

    def consume(self, scope, status, allowed):
        # Consume once. A hint is never executable on its own.
        value = self.value if self.scope == scope and status == 'loaded' else None
        self.invalidate()
        return value if isinstance(value,str) and value in allowed else None
