"""Process-only bounded cache. No account reports are saved to disk."""

from collections import OrderedDict
from datetime import datetime, timezone
import json
import threading
import time


class ReportCache:
    MAX_BYTES = 32 * 1024 * 1024

    def __init__(self, path=None):
        self.lock = threading.RLock()
        self.entries = OrderedDict()
        self.size = 0

    def get_with_fetched(self, key, max_age_seconds=1800):
        with self.lock:
            item = self.entries.get(key)
            if not item or time.monotonic() - item[0] >= max_age_seconds:
                return None
            self.entries.move_to_end(key)
            return json.loads(item[2]), item[1]

    def get(self, key, max_age_seconds=1800):
        entry = self.get_with_fetched(key, max_age_seconds)
        return entry[0] if entry else None

    def put(self, key, payload):
        data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
        if len(data) > self.MAX_BYTES:
            return
        with self.lock:
            if key in self.entries:
                self.size -= len(self.entries.pop(key)[2])
            self.entries[key] = (
                time.monotonic(),
                datetime.now(timezone.utc).isoformat(),
                data,
            )
            self.size += len(data)
            while self.size > self.MAX_BYTES or len(self.entries) > 256:
                self.size -= len(self.entries.popitem(last=False)[1][2])

    def stats(self):
        with self.lock:
            stamps = [v[1] for v in self.entries.values()]
            return dict(
                entries=len(stamps),
                payload_bytes=self.size,
                oldest=min(stamps, default=None),
                newest=max(stamps, default=None),
            )

    def prune(self, max_age_seconds=86400):
        with self.lock:
            cutoff = time.monotonic() - max_age_seconds
            keys = [k for k, v in self.entries.items() if v[0] <= cutoff]
            for k in keys:
                self.size -= len(self.entries.pop(k)[2])
            return len(keys)

    def clear(self):
        with self.lock:
            self.entries.clear()
            self.size = 0
