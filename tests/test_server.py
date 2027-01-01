import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from agent.auth import OAuth
from agent.core import ORIGIN, Plan, Problem, Settings
from agent.reports import Batch, Row, number
from agent.server import Ask, Service, create

from .test_auth import Memory
from .test_google import account


class App(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for mod in ("agent.catalog.HOME", "agent.inventory.HOME"):
            self.enterContext(patch(mod, Path(tmp.name)))
        self.enterContext(patch("agent.planner.Planner.warmup", return_value="Skipped"))
        self.s = Service(
            Settings(),
            OAuth(
                Memory(
                    a={"email": "user@example.invalid", "refresh": "sensitive-fixture"}
                )
            ),
        )
        self.s.inventory = [account("admob")]
        self.client = TestClient(
            create(self.s), base_url=ORIGIN, headers={"X-Voice": "1"}
        )
        token = self.s.launch
        self.assertEqual(
            self.client.post("/api/unlock", headers={"X-Launch": token}).status_code,
            200,
        )
        self.assertEqual(
            self.client.post("/api/unlock", headers={"X-Launch": token}).status_code,
            403,
        )

    def test_callback(self):
        self.s.auth.finish = Mock(return_value="a")
        self.s.discover_async = Mock()
        res = self.client.get("/?state=x&code=private-fixture", follow_redirects=False)
        self.assertEqual(res.status_code, 303)
        self.assertEqual(res.headers["location"], "/oauth/connected")
        self.assertNotIn("private-fixture", res.text)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_start(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        self.assertEqual(
            self.client.get(
                "/api/accounts", headers={"origin": "https://example.invalid"}
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                "/api/accounts", headers={"Host": "example.invalid"}
            ).status_code,
            403,
        )
        self.assertNotIn("sensitive-fixture", self.client.get("/api/accounts").text)
        self.assertEqual(
            self.client.post("/api/report", json={"url": "fixture"}).status_code, 422
        )
        self.assertEqual(
            self.client.post(
                "/api/report", json={"question": "x", "scope": "stale"}
            ).status_code,
            400,
        )
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/accounts").status_code, 401)

    def test_fail_closed(self):
        self.s.registry.readers["admob"] = Mock(
            side_effect=ValueError("sensitive-fixture")
        )
        res = self.client.post("/api/report", json={"plan": {"tool": "admob"}})
        self.assertEqual(res.status_code, 400)
        self.assertNotIn("sensitive-fixture", res.text)

    def test_ads_missing_resource_explains_discovery_requirements(self):
        with self.assertRaises(Problem) as context:
            self.s.ask(
                Ask(plan=Plan(tool="ads", metric="spend"))
            )
        self.assertIn("Google Ads API is enabled", str(context.exception))

    def test_session(self):
        self.s.registry.readers["admob"] = lambda r, p, w: Batch(
            "USD", [Row(str(w[0]), "x", "X", {"revenue": number(17)})]
        )
        self.s.planner.plan = Mock(return_value=Plan(tool="admob", period="yesterday"))
        with tempfile.TemporaryDirectory() as tmp:
            prev = os.getcwd()
            try:
                os.chdir(tmp)
                for q in ["AdMob revenue yesterday", "Again"]:
                    res = self.client.post("/api/report", json={"question": q})
                    self.assertEqual(res.json()["cards"][0]["value"], "17 USD")
                self.assertEqual(
                    self.s.planner.plan.call_args.args[1]["period"], "yesterday"
                )
                self.assertFalse(list(Path(tmp).iterdir()))
                self.client.post("/api/clear")
                self.assertFalse(self.s.context)
            finally:
                os.chdir(prev)
