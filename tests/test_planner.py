import json
import os
import unittest

import httpx

from agent.core import Problem, Resource, Settings
from agent.planner import Planner, Registry, detect


class Routing(unittest.TestCase):
    def model(self, output):
        def handle(req):
            self.assertEqual(req.url.path, "/v1/chat/completions")
            self.assertEqual(req.headers.get("authorization"), "Bearer test-token")
            body = json.loads(req.content)
            self.assertEqual(body["model"], Settings().model)
            self.assertEqual(body["response_format"]["type"], "json_object")
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": json.dumps(output)}}]},
            )

        os.environ["HF_TOKEN"] = "test-token"
        return Planner(Settings(), httpx.Client(transport=httpx.MockTransport(handle)))

    def test_plans(self):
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
        plan = self.model(dict(tool="ads", metric="spend")).plan("Google Ads spend")
        with self.assertRaises(Problem):
            reg.resolve(plan, rows)
        self.assertEqual(reg.resolve(plan, rows, rows[1].key).owner, "b")
