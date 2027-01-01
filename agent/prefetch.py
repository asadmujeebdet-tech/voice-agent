"""Adaptive, bounded prefetch of completed-day reporting windows."""

from .portfolio import portfolio_cache_key
import math
import threading
import time

from .analytics import run
from .core import Plan


class PrefetchScheduler:
    # Keep at least half of the conservative 2,880-operation Explorer allowance
    # available for interactive requests and discovery.
    DAILY_PREFETCH_BUDGET = 1440

    def __init__(self, service, interval_minutes=30):
        self.service = service
        self.base_interval = max(0, int(interval_minutes))
        self.stop_event = threading.Event()
        self.inventory_refresh_seconds = 24 * 3600
        self.last_inventory_refresh = time.monotonic()
        self.thread = None
        if self.base_interval:
            self.thread = threading.Thread(
                target=self._loop, name="voice-agent-prefetch", daemon=True
            )
            self.thread.start()

    @property
    def enabled(self):
        return bool(
            self.thread and self.thread.is_alive() and not self.stop_event.is_set()
        )

    @classmethod
    def interval_for_accounts(cls, account_count, base_interval=30):
        quota_interval = math.ceil(
            max(1, account_count) * 3 * 1440 / cls.DAILY_PREFETCH_BUDGET
        )
        return max(30, int(base_interval or 30), quota_interval)

    @property
    def effective_interval_minutes(self):
        if not self.base_interval:
            return 0
        with self.service.lock:
            account_count = len(self.service.inventory)
        return self.interval_for_accounts(account_count, self.base_interval)

    def _loop(self):
        # Warm the local cache once after service initialization, then use the
        # account-count-aware interval. Google APIs are never described as live.
        self.run_once()
        while not self.stop_event.wait(self.effective_interval_minutes * 60):
            self.run_once()
            if (
                time.monotonic() - self.last_inventory_refresh
                >= self.inventory_refresh_seconds
            ):
                try:
                    self.service.refresh()
                except Exception:
                    pass
                self.last_inventory_refresh = time.monotonic()

    def run_once(self):
        service = self.service
        try:
            service.cache.prune()
        except Exception:
            pass
        with service.lock:
            resources = list(service.inventory)
        metrics = {"ga4": "users", "admob": "revenue", "ads": "spend"}
        for resource in resources:
            for period in ("today", "yesterday", "last30"):
                try:
                    plan = Plan(
                        tool=resource.source,
                        metric=metrics[resource.source],
                        period=period,
                        group="total",
                        action="summary",
                    )
                    key = portfolio_cache_key(resource, plan)
                    ttl = (
                        900
                        if period == "today"
                        else (
                            6 * 3600 if period == "yesterday" else service.prefetch_ttl
                        )
                    )
                    if service.cache.get(key, ttl):
                        continue
                    result = run(service.registry, plan, resource)
                    service.cache.put(key, result)
                except Exception:
                    # A background failure must not interrupt foreground requests.
                    continue

    def close(self):
        self.stop_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2)
