import ast
import os
import unittest
from datetime import date
from unittest.mock import Mock, patch

import httpx

from agent.analytics import analyze, run
from agent.core import ROOT, Plan, Problem, Settings, periods
from agent.planner import Planner
from agent.reports import Batch, Reports, Row, number

from .test_google import WINDOW, account, client


class Guardrails(unittest.TestCase):
    def test_no_db(self):
        forbidden = {"sqlite3", "sqlalchemy", "pymongo", "redis", "duckdb", "psycopg"}
        for path in (ROOT / "agent").glob("*.py"):
            tree = ast.parse(path.read_text("utf8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    self.assertFalse(
                        {n.name.split(".")[0] for n in node.names} & forbidden
                    )
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn((node.module or "").split(".")[0], forbidden)

    def test_ui_build(self):
        import re

        folder = ROOT / "frontend" / "dist"
        assets = re.findall(
            r'"/(assets/[^"]+)"', (folder / "index.html").read_text("utf8")
        )
        self.assertTrue(assets)
        self.assertTrue(all((folder / x).is_file() for x in assets))

    def test_offline(self):
        def offline(req):
            raise httpx.ConnectError("offline")

        with patch.dict(os.environ, {"HF_TOKEN": ""}):
            llm = Planner(Settings(), httpx.Client(transport=httpx.MockTransport(offline)))
            self.assertEqual(llm.status(), "Missing HF_TOKEN")
            with self.assertRaises(Problem):
                llm.plan("Spend today")

    def test_ads_direct(self):
        def respond(req):
            if req.url.path.endswith("listAccessibleCustomers"):
                return httpx.Response(200, json={"resourceNames": ["customers/37"]})
            if req.url.host == "googleads.googleapis.com":
                return httpx.Response(
                    200,
                    json={
                        "results": [
                            {
                                "customer": {
                                    "status": "ENABLED",
                                    "currencyCode": "USD",
                                    "timeZone": "UTC",
                                    "id": "37",
                                }
                            }
                        ]
                    },
                )
            return httpx.Response(200, json={})

        rows, _ = client(respond).discover("abc")
        self.assertEqual([(r.id, r.manager) for r in rows], [("37", "")])

    def test_ga4_restriction(self):
        g = client(
            lambda req: httpx.Response(
                200,
                json={
                    "metadata": {
                        "schemaRestrictionResponse": {"activeMetricRestrictions": [{}]}
                    }
                },
            )
        )
        with self.assertRaises(Problem):
            Reports(g).ga4(account("ga4"), Plan(tool="ga4"), WINDOW)

    def test_change(self):
        p = Plan(tool="admob", period="last_week", compare="week")
        now, old = periods(p, "UTC", date(2025, 1, 1))
        self.assertEqual(str(old[0]), "2024-12-16")
        reg = Mock()
        reg.read.side_effect = [
            Batch("USD", [Row(str(d), "x", "X", {"revenue": number(v)})])
            for d, v in [(now[0], "12.50"), (old[0], "10")]
        ]
        with patch("agent.analytics.periods", return_value=(now, old)):
            result = run(reg, p, account("admob"))
        self.assertEqual(result["cards"][0]["change"], "25%")
        self.assertIsNone(result["series"][1]["y"])
        self.assertEqual(result["series"][1]["change"], "—")

    def test_ambiguous(self):
        batch = Batch(
            "USD",
            [Row("2026-12-01", k, "GPS", {"revenue": number(2)}) for k in ("x", "y")],
        )
        with self.assertRaises(Problem):
            analyze(
                batch,
                account("admob"),
                Plan(tool="admob", group="app", match="GPS"),
                WINDOW,
            )

    def test_auth_retry(self):
        replies = iter([httpx.Response(401), httpx.Response(200, json={})])
        g = client(lambda req: next(replies))
        g.request(
            "a", "ga4", "https://analyticsadmin.googleapis.com/v1beta/accountSummaries"
        )
        self.assertTrue(g.auth.access.call_args.args[-1])
