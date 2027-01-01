import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from agent.prefetch import PrefetchScheduler


class PrefetchTests(unittest.TestCase):
    def test_disabled_by_default(self):
        service = Mock()
        scheduler = PrefetchScheduler(service, 0)
        self.assertFalse(scheduler.enabled)
        self.assertEqual(scheduler.effective_interval_minutes, 0)
        scheduler.close()

    def test_enabled_is_opt_in(self):
        service = SimpleNamespace(
            lock=threading.RLock(),
            inventory=[],
            cache=SimpleNamespace(prune=Mock()),
        )
        scheduler = PrefetchScheduler(service, 30)
        try:
            self.assertTrue(scheduler.enabled)
            self.assertGreaterEqual(scheduler.effective_interval_minutes, 30)
        finally:
            scheduler.close()


if __name__ == "__main__":
    unittest.main()
