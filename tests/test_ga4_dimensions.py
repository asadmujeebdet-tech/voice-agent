"""GA4 event/screen/version dimensions, filters, funnel, aliases, history."""

import json
import unittest
from datetime import date
from unittest.mock import Mock

import httpx

from agent.analytics import funnel_steps
from agent.conversation import resolve_entity_aliases
from agent.core import Plan, Resource, Settings
from agent.google import Google
from agent.planner import Planner
from agent.reports import Reports
from agent.slots import extract_slots

WINDOW = (date(2027, 1, 1), date(2027, 1, 1))


def ga4_account():
    return Resource(
        owner="a",
        source="ga4",
        id="123",
        name="voice-translator-5067c",
        zone="Asia/Karachi",
        currency="USD",
    )


def reports(handler):
    auth = Mock()
    auth.access.return_value = "fixture"
    auth.vault.get.return_value = "fixture"
    transport = httpx.MockTransport(handler)
    google = Google(
        auth, Settings(), client=httpx.Client(transport=transport)
    )
    return Reports(google)


class PlanValidation(unittest.TestCase):
    def test_event_screen_version_groups(self):
        for group in ("event", "screen", "version"):
            plan = Plan(tool="ga4", metric="users", group=group, action="rank")
            self.assertEqual(plan.group, group)

    def test_dimension_filter_allowlist(self):
        Plan(
            tool="ga4",
            metric="events",
            group="event",
            dimension_filter="appVersion=1.55",
        )
        Plan(
            tool="ga4",
            metric="events",
            group="event",
            dimension_filter="customEvent:sound_name=air_horn",
        )
        with self.assertRaises(ValueError):
            Plan(
                tool="ga4",
                metric="events",
                dimension_filter="userId=123",
            )
        with self.assertRaises(ValueError):
            Plan(tool="admob", metric="revenue", dimension_filter="appVersion=1.55")

    def test_funnel_requires_two_distinct_steps(self):
        Plan(
            tool="ga4",
            metric="users",
            group="screen",
            action="funnel",
            steps=["SplashActivity", "MainLandingActivity"],
        )
        with self.assertRaises(ValueError):
            Plan(
                tool="ga4",
                metric="users",
                group="screen",
                action="funnel",
                steps=["SplashActivity"],
            )
        with self.assertRaises(ValueError):
            Plan(tool="ga4", metric="users", steps=["A", "B"])


class Ga4Reader(unittest.TestCase):
    def test_event_breakdown_with_version_filter(self):
        seen = []

        def handler(req):
            body = json.loads(req.content)
            seen.append(body)
            dims = [d["name"] for d in body["dimensions"]]
            if "date" in dims:
                rows = [
                    {
                        "dimensionValues": [
                            {"value": "20270101"},
                            {"value": "Splash_Launch"},
                        ],
                        "metricValues": [{"value": "232"}],
                    },
                    {
                        "dimensionValues": [
                            {"value": "20270101"},
                            {"value": "Language_After_Splash"},
                        ],
                        "metricValues": [{"value": "88"}],
                    },
                ]
            else:
                rows = [
                    {
                        "dimensionValues": [{"value": "Splash_Launch"}],
                        "metricValues": [{"value": "232"}],
                    },
                    {
                        "dimensionValues": [{"value": "Language_After_Splash"}],
                        "metricValues": [{"value": "88"}],
                    },
                ]
            return httpx.Response(200, json={"rows": rows, "rowCount": len(rows)})

        plan = Plan(
            tool="ga4",
            metric="users",
            group="event",
            action="rank",
            period="yesterday",
            dimension_filter="appVersion=1.55",
        )
        batch = reports(handler).ga4(ga4_account(), plan, WINDOW)
        self.assertEqual(
            {r.label: r.values["users"] for r in batch.totals},
            {"Splash_Launch": 232, "Language_After_Splash": 88},
        )
        self.assertEqual(
            seen[0]["dimensionFilter"]["filter"],
            {
                "fieldName": "appVersion",
                "stringFilter": {"matchType": "EXACT", "value": "1.55"},
            },
        )

    def test_funnel_filter_uses_in_list(self):
        seen = []

        def handler(req):
            seen.append(json.loads(req.content))
            return httpx.Response(200, json={"rows": [], "rowCount": 0})

        plan = Plan(
            tool="ga4",
            metric="users",
            group="screen",
            action="funnel",
            period="yesterday",
            steps=["SplashActivity", "MainLandingActivity"],
        )
        reports(handler).ga4(ga4_account(), plan, WINDOW)
        self.assertEqual(
            seen[0]["dimensionFilter"]["filter"]["inListFilter"]["values"],
            ["SplashActivity", "MainLandingActivity"],
        )


class FunnelMath(unittest.TestCase):
    def test_drop_off(self):
        steps = funnel_steps(
            ["SplashActivity", "LanguageActivity", "MainLandingActivity"],
            {
                "SplashActivity": 190,
                "LanguageActivity": 87,
                "MainLandingActivity": 76,
            },
        )
        self.assertEqual(steps[-1]["conversion_from_first_pct"], 40.0)
        self.assertEqual(steps[1]["drop_from_previous"], 103)
        self.assertEqual(steps[1]["drop_from_previous_pct"], 54.2)

    def test_missing_step_flagged(self):
        steps = funnel_steps(["A", "B"], {"A": 10})
        self.assertTrue(steps[1]["missing"])
        self.assertEqual(steps[1]["users"], 0)


class AliasesAndSlots(unittest.TestCase):
    def test_alias_rewrite(self):
        text, matched = resolve_entity_aliases(
            "active users in Voice Changer in 2024",
            {"voice changer": "voice-translator-5067c"},
        )
        self.assertIn("voice-translator-5067c", text)
        self.assertEqual(matched, [("voice changer", "voice-translator-5067c")])

    def test_new_metric_slots(self):
        self.assertEqual(extract_slots("new users yesterday")["metric"], "new_users")
        self.assertEqual(
            extract_slots("engagement rate last 7 days")["metric"],
            "engagement_rate",
        )
        self.assertEqual(
            extract_slots("users by app version last 28 days")["group"], "version"
        )
        self.assertEqual(
            extract_slots("drop from Splash to Home yesterday")["action"], "funnel"
        )


class ConverseHistory(unittest.TestCase):
    def test_history_and_numbers_allowed(self):
        captured = {}

        def handler(req):
            if req.url.path.endswith("/tags"):
                return httpx.Response(
                    200, json={"models": [{"name": "qwen3:4b"}]}
                )
            captured.update(json.loads(req.content))
            return httpx.Response(
                200,
                json={
                    "message": {
                        "content": json.dumps(
                            {
                                "answer": "For example, 100 users with 40 reaching Home is a 60% drop."
                            }
                        )
                    }
                },
            )

        planner = Planner(
            Settings(),
            client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        answer = planner.converse(
            "explain that with an example",
            "en",
            history=[
                {"role": "user", "content": "what is drop-off?"},
                {"role": "assistant", "content": "Users leaving a funnel."},
            ],
        )
        self.assertIn("60%", answer)
        roles = [m["role"] for m in captured["messages"]]
        self.assertEqual(roles, ["system", "user", "assistant", "user"])


if __name__ == "__main__":
    unittest.main()
