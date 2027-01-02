"""Phase 3: prompt files, typed tools, evidence verification."""

import unittest

from agent.core import Plan, Problem
from agent.evidence import unverified_numbers, verify_answer
from agent.prompts import REQUIRED, load_prompt, persona
from agent.tools import TOOLS, tool_catalog, tool_for_plan, validate_tool_call


class PromptFiles(unittest.TestCase):
    def test_all_prompts_load_with_placeholders(self):
        planner = load_prompt(
            "planner",
            today="2027-01-02",
            allowed_tools="{}",
            selected_source="auto",
            previous_context="null",
            catalog="[]",
        )
        self.assertIn("2027-01-02", planner)
        self.assertIn("voice-translator-5067c", planner)
        converse = load_prompt("converse", persona=persona(), language="ur")
        self.assertIn("language ur", converse)
        self.assertTrue(load_prompt("clarify"))
        self.assertEqual(set(REQUIRED), {"planner", "converse", "persona", "clarify"})

    def test_unknown_prompt_fails_closed(self):
        with self.assertRaises(Problem):
            load_prompt("does-not-exist")


class TypedTools(unittest.TestCase):
    def test_catalog_has_one_tool_per_source(self):
        catalog = tool_catalog()
        for name in (
            "ga4_report",
            "ga4_funnel",
            "admob_report",
            "ads_report",
            "clarify",
            "converse",
        ):
            self.assertIn(name, catalog)
        self.assertIn("users", catalog["ga4_report"]["metrics"])
        self.assertNotIn("spend", catalog["ga4_report"]["metrics"])

    def test_valid_tool_calls_become_plans(self):
        plan = validate_tool_call(
            "ga4_funnel",
            {
                "metric": "users",
                "group": "screen",
                "period": "yesterday",
                "steps": ["SplashActivity", "MainLandingActivity"],
            },
        )
        self.assertEqual(plan.action, "funnel")
        self.assertEqual(tool_for_plan(plan), "ga4_funnel")
        plan = validate_tool_call(
            "admob_report", {"metric": "revenue", "group": "app", "period": "last7"}
        )
        self.assertEqual(plan.tool, "admob")

    def test_invalid_tool_calls_fail_closed(self):
        with self.assertRaises(Problem):
            validate_tool_call("ga4_report", {"metric": "spend"})
        with self.assertRaises(Problem):
            validate_tool_call("ads_report", {"metric": "users"})
        with self.assertRaises(Problem):
            validate_tool_call("made_up_tool", {})
        with self.assertRaises(Problem):
            validate_tool_call(
                "ga4_report",
                {"metric": "users", "dimension_filter": "userId=123"},
            )


class EvidenceVerification(unittest.TestCase):
    def result(self, answer):
        return {
            "answer": answer,
            "range": "2024-01-01 – 2024-12-31",
            "cards": [
                {
                    "key": "users",
                    "value": "146,473",
                    "prior": "—",
                    "delta": "—",
                    "change": "—",
                }
            ],
            "ranking": [],
            "warnings": [],
        }

    def test_verified_answer_passes(self):
        result = verify_answer(self.result("Active users were 146,473 in 2024."))
        self.assertTrue(result["evidence_verified"])
        self.assertIn("146,473", result["answer"])

    def test_hallucinated_number_is_replaced(self):
        result = verify_answer(
            self.result("Active users were 999,999 and revenue grew 47%.")
        )
        self.assertFalse(result["evidence_verified"])
        self.assertNotIn("999,999", result["answer"])
        self.assertIn("146,473", result["answer"])
        self.assertTrue(any("Unverified" in w for w in result["warnings"]))

    def test_unverified_detection(self):
        bad = unverified_numbers("Users 146473, sessions 603016", self.result(""))
        self.assertEqual(bad, ["603016"])


if __name__ == "__main__":
    unittest.main()
