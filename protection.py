"""Reserve attempts before running the password hash, including concurrent requests."""
import threading
import time


class LoginLimit:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.attempts = {}

    def check(self, ip, name, verify):
        keys = (("ip", ip), ("account", name))
        with self.lock:
            now = self.clock()
            for key, entries in list(self.attempts.items()):
                while entries and entries[0][0] <= now - 60:
                    entries.pop(0)
                if not entries:
                    del self.attempts[key]
            if any(len(self.attempts.get(k, ())) >= 5 for k in keys):
                return None
            ticket = (now, object())
            for k in keys:
                self.attempts.setdefault(k, []).append(ticket)
        if not verify():
            return False
        with self.lock:
            for k in keys:
                entries = self.attempts.get(k, [])
                if ticket in entries:
                    entries.remove(ticket)
        return True
