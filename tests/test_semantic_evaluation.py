import json
import unittest
from pathlib import Path

from agent.intelligence.evaluation import score_pairs
from agent.intelligence.semantic_registry import metric_mentions


class SemanticEvaluationTests(unittest.TestCase):
    def test_starter_question_set_has_expected_source_metric_pairs(self):
        path = Path(__file__).parent / "fixtures" / "analytics_questions.json"
        cases = json.loads(path.read_text("utf-8"))
        self.assertGreaterEqual(len(cases), 20)
        scores = []
        for case in cases:
            with self.subTest(question=case["question"]):
                actual = {
                    (item["source"], item["metric"])
                    for item in metric_mentions(case["question"])
                }
                expected = {tuple(item) for item in case["expected"]}
                score = score_pairs(actual, expected)
                scores.append(score)
                self.assertTrue(
                    score["exact_match"],
                    f'{case["question"]}: expected {expected}, got {actual}',
                )
        self.assertEqual(len(scores), len(cases))


if __name__ == "__main__":
    unittest.main()
