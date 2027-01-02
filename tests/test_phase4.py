"""Phase 4 scenarios: English/Urdu, streaming, safety, eval gate."""

import json
import unittest
from pathlib import Path

from agent.conversation import counter_question
from agent.core import Plan, Problem, Resource, Settings, periods
from agent.planner import Planner, detect
from agent.providers import _sentence_stream
from agent.router import fast_plan
from agent.tools import validate_tool_call
from evals.run_evals import predict


def resource(source, name, rid="123"):
    return Resource(owner="a", source=source, id=rid, name=name,
                    zone="Asia/Karachi", currency="USD")


RESOURCES = [
    resource("ga4", "voice-translator-5067c"),
    resource("admob", "GPS Maps", "pub-1234567890123456"),
    resource("ads", "Campaigns", "456"),
]


class Languages(unittest.TestCase):
    def test_english_and_urdu_detection(self):
        self.assertEqual(detect("How many active users yesterday?"), "en")
        self.assertEqual(detect("کل کتنے فعال صارفین تھے"), "ur")
        self.assertEqual(detect("AdMob ki kamai kal kitni thi"), "ur")

    def test_urdu_counter_question(self):
        cq = counter_question(
            "ایپ کیسا چل رہا ہے؟", RESOURCES,
            {"voice changer": "voice-translator-5067c"}, language="ur",
        )
        self.assertIsNotNone(cq)
        self.assertIn("کس ایپ", cq["question"])

    def test_eval_set_passes_threshold(self):
        questions = json.loads(
            Path("evals/questions.json").read_text(encoding="utf-8")
        )
        passed = sum(
            all(predict(q["question"]).get(k) == v
                for k, v in q["expected"].items())
            for q in questions
        )
        self.assertGreaterEqual(passed / len(questions), 0.85)


class Scenarios(unittest.TestCase):
    def test_write_requests_blocked(self):
        self.assertEqual(
            fast_plan("Pause my campaign budget"), {"unsupported": "write"}
        )
        self.assertEqual(
            fast_plan("Increase the bid for my ad"), {"unsupported": "write"}
        )

    def test_future_dates_rejected(self):
        plan = Plan(tool="ga4", metric="users", period="custom",
                    start="2999-01-01", end="2999-01-31")
        with self.assertRaises(Problem):
            periods(plan, "Asia/Karachi")

    def test_prompt_injection_cannot_create_tool(self):
        with self.assertRaises(Problem):
            validate_tool_call(
                "ga4_report",
                {"metric": "users; DROP TABLE accounts"},
            )
        with self.assertRaises(Problem):
            validate_tool_call("shell", {"cmd": "rm -rf /"})

    def test_ambiguous_revenue_asks_not_guesses(self):
        cq = counter_question("What is the revenue?", RESOURCES)
        self.assertEqual(cq["slot"], "source")

    def test_sentence_stream_for_tts(self):
        sentences = list(
            _sentence_stream(iter(["Users ", "rose. ", "Earnings ", "fell too."]))
        )
        self.assertEqual(sentences, ["Users rose.", "Earnings fell too."])

    def test_converse_stream_sentences(self):
        class FakeProvider:
            def status(self):
                return "Ready"

            def chat_stream(self, messages, **kwargs):
                yield "Drop-off means users leaving. "
                yield "For example, 100 users in, 40 reach Home."

        planner = Planner(Settings(), provider=FakeProvider())
        sentences = list(planner.converse_stream("What is drop-off?", "en"))
        self.assertEqual(len(sentences), 2)
        self.assertIn("100 users", sentences[1])


if __name__ == "__main__":
    unittest.main()
