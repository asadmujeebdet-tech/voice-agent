import tempfile, unittest
from pathlib import Path
from agent.cache import ReportCache

class CacheTests(unittest.TestCase):
    def test_roundtrip_and_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=ReportCache(Path(tmp)/"reports.sqlite3")
            cache.put("key",{"value":"12 USD"})
            self.assertEqual(cache.get("key"),{"value":"12 USD"})
            cache.clear()
            self.assertIsNone(cache.get("key"))
