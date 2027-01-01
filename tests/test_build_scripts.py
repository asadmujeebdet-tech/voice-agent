import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WindowsBuildTests(unittest.TestCase):
    def test_frontend_dist_is_ignored(self):
        ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertRegex(ignored, r"(?m)^/?frontend/dist/?$")

    def test_start_builds_missing_or_stale_frontend(self):
        start = (ROOT / "Start.cmd").read_text(encoding="utf-8").lower()
        self.assertIn("frontend\\dist\\index.html", start)
        self.assertIn("lastwritetimeutc", start)
        self.assertIn("frontend\\src", start)
        self.assertIn("npm run build", start)


if __name__ == "__main__":
    unittest.main()
