import unittest
from agent.language import explain


class FreshnessNarrativeTests(unittest.TestCase):
    def test_today_answer_says_incomplete_and_when_fetched(self):
        result = {
            "plan": {
                "language": "en",
                "metric": "spend",
                "action": "summary",
                "match": "",
                "order": "high",
            },
            "ranking": [],
            "cards": [{"value": "120 PKR", "prior": "—", "delta": "—", "change": "—"}],
            "comparison": "",
            "series": [],
            "warnings": ["Today is incomplete in this reporting time zone."],
            "fetched": "2026-12-31T10:15:00+00:00",
        }
        answer, _ = explain(result)
        self.assertIn("Today is incomplete", answer)
        self.assertIn("2026-12-31T10:15:00+00:00", answer)


if __name__ == "__main__":
    unittest.main()
