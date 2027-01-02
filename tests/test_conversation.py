import unittest
from unittest.mock import patch

from agent.conversation import request_plan
from agent.core import Resource


class ConversationRouting(unittest.TestCase):
    def test_selected_source_mismatch_returns_explanation_instead_of_crashing(self):
        resources = [
            Resource(
                source="ga4",
                owner="owner",
                name="Voice Changer",
                id="123456789",
                zone="UTC",
                currency="USD",
            )
        ]
        with patch(
            "agent.conversation.metric_mentions",
            return_value=[{"source": "ads", "metric": "spend", "term": "google ads spend"}],
        ):
            result = request_plan(
                service=object(),
                question="Google Ads spend yesterday",
                previous=None,
                selected="ga4",
                lang="",
                resources=resources,
            )

        self.assertEqual(result["type"], "message")
        self.assertIn("GOOGLE ADS", result["answer"])
        self.assertIn("GA4", result["answer"])


if __name__ == "__main__":
    unittest.main()
