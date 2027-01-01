import json
import unittest
from unittest.mock import patch

import httpx

from agent.core import Problem, Resource, Settings
from agent.planner import Planner, Registry, detect


class Routing(unittest.TestCase):
    def model(self, output):
        def handle(req):
            self.assertEqual(req.url.path, "/v1/chat/completions")
            payload = json.loads(req.content)
            self.assertEqual(payload["model"], "Qwen/Qwen4-35B-A3B")
            self.assertEqual(req.headers["authorization"], "Bearer test-token")
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": json.dumps(output)}}]},
            )

        return Planner(Settings(), httpx.Client(transport=httpx.MockTransport(handle)))

    def test_plans(self):
        with patch.dict("os.environ", {"HF_TOKEN": "test-token"}):
            for tool, metric in [("ads", "spend"), ("admob", "revenue")]:
                p = self.model(dict(tool=tool, metric=metric)).plan("kal ki kamai")
                self.assertEqual((p.tool, p.language), (tool, "ur"))
            for output in [
                dict(tool="delete"),
                dict(tool="ga4", account="123"),
                dict(tool="ads", metric="users"),
            ]:
                with self.assertRaises(Problem):
                    self.model(output).plan("spend")

    def test_language(self):
        for s, l in [
            ("مینوں دسو", "pa"),
            ("آمدنی کتنی ہے", "ur"),
            ("ਖਰਚਾ", "pa"),
            ("revenue", "en"),
            ("kitna", "ur"),
        ]:
            self.assertEqual(detect(s), l)

    def test_ownership(self):
        reg = Registry()
        reg.register("ads", None)
        rows = [
            Resource(
                source="ads", owner=i, name="Ads", id="23", zone="UTC", currency="PKR"
            )
            for i in ["a", "b"]
        ]
        with patch.dict("os.environ", {"HF_TOKEN": "test-token"}):
            plan = self.model(dict(tool="ads", metric="spend")).plan("Google Ads spend")
        with self.assertRaises(Problem):
            reg.resolve(plan, rows)
        self.assertEqual(reg.resolve(plan, rows, rows[1].key).owner, "b")

    def test_token_required(self):
        with patch.dict("os.environ", {}, clear=True):
            planner = Planner(Settings(), httpx.Client(transport=httpx.MockTransport(
                lambda req: httpx.Response(500)
            )))
            self.assertEqual(planner.status(), "Token missing")
            with self.assertRaises(Problem):
                planner.plan("Google Ads spend")
