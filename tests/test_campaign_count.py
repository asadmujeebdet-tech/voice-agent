import unittest
from unittest.mock import Mock

from agent.conversation import request_plan
from agent.core import Plan, Resource
from agent.reports import Reports


class CampaignCount(unittest.TestCase):
    def test_campaign_question_routes_to_ads_count(self):
        service = Mock()
        resources = [
            Resource(
                owner="owner",
                source="ads",
                id="123",
                name="Ads account",
                zone="UTC",
                currency="USD",
            )
        ]
        plan = request_plan(
            service, "How many campaigns do we have?", None, "", "en", resources
        )
        self.assertEqual((plan.tool, plan.metric), ("ads", "campaigns"))

    def test_count_is_unique_and_not_date_segmented(self):
        google = Mock()
        google.search.return_value = [
            {"customer": {"currencyCode": "USD", "timeZone": "UTC"}, "campaign": {"id": "1"}},
            {"customer": {"currencyCode": "USD", "timeZone": "UTC"}, "campaign": {"id": "1"}},
            {"customer": {"currencyCode": "USD", "timeZone": "UTC"}, "campaign": {"id": "2"}},
        ]
        resource = Resource(
            owner="owner",
            source="ads",
            id="123",
            name="Ads account",
            zone="UTC",
            currency="USD",
        )
        batch = Reports(google).ads(
            resource, Plan(tool="ads", metric="campaigns"), None
        )
        self.assertEqual(batch.rows[0].values["campaigns"], 2)
        query = google.search.call_args.args[2]
        self.assertIn("campaign.status != 'REMOVED'", query)
        self.assertNotIn("segments.date", query)
