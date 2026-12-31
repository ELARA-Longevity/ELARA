"""In-process host controls over the stateless public research adapters.

The host authenticates callers and retains grants. Never accept a grant, scope
or return address from the wire. This module stores no message bodies.
"""

import json
import time
from dataclasses import dataclass
from threading import Lock

from research import handle, render


@dataclass(frozen=True, slots=True)
class Scope:
    environment: str
    principal: str
    conversation: str
    transport: str

    def __post_init__(self):
        for value in (self.environment, self.principal, self.conversation):
            if type(value) is not str or not value.strip() or len(value) > 128:
                raise ValueError("Invalid host scope")
        if self.transport not in ("web", "telegram", "omega"):
            raise ValueError("Unknown transport")


class ResearchHost:
    """Issue single-use references to one host operation. No delivery or learning."""

    def __init__(self, clock=time.monotonic):
        self._now = clock
        self._active = {}
        self._lock = Lock()

    def issue(self, scope, seconds=30):
        if type(scope) is not Scope or type(seconds) is not int or not 1 <= seconds <= 60:
            raise ValueError("Invalid scope or lifetime")
        with self._lock:
            now = self._now()
            self._active = {k: v for k, v in self._active.items() if v[1] > now}
            if len(self._active) >= 1024:
                raise RuntimeError("Too many pending requests")
            grant = object()
            self._active[grant] = scope, now + seconds
            return grant

    def revoke(self, grant):
        with self._lock:
            self._active.pop(grant, None)

    def respond(self, grant, scope, payload):
        if type(grant) is not object or type(scope) is not Scope:
            raise PermissionError("Access denied")
        with self._lock:
            assigned = self._active.pop(grant, None)
            if not assigned or assigned[0] != scope or assigned[1] <= self._now():
                raise PermissionError("Access denied")
        result = handle(payload)
        if scope.transport == "telegram":
            return render(result)
        if scope.transport == "omega":
            return json.dumps(result, ensure_ascii=False)
        return result
