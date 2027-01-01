import unittest
from unittest.mock import patch

from agent.core import Plan, Resource
import agent.portfolio as portfolio


class PortfolioResilienceTests(unittest.TestCase):
    def test_multiple_currencies_timezones_and_partial_failure(self):
        resources = [
            Resource(owner="a" * 64, source="ads", id="101", name="US Ads", zone="America/New_York", currency="USD"),
            Resource(owner="b" * 64, source="ads", id="202", name="Pakistan Ads", zone="Asia/Karachi", currency="PKR"),
            Resource(owner="c" * 64, source="ads", id="303", name="Offline Ads", zone="UTC", currency="EUR"),
        ]

        def fake_run(registry, plan, resource):
            if resource.id == "303":
                raise RuntimeError("simulated account failure")
            amount = "12.50 USD" if resource.currency == "USD" else "2500 PKR"
            return {
                "cards": [
                    {"key": "spend", "value": amount},
                    {"key": "clicks", "value": "10"},
                    {"key": "impressions", "value": "100"},
                    {"key": "conversions", "value": "2"},
                    {"key": "interactions", "value": "10"},
                ],
                "range": "completed day",
            }

        with patch.object(portfolio, "run", side_effect=fake_run):
            result = portfolio.report_portfolio(
                object(),
                Plan(tool="ads", metric="spend", period="last7"),
                resources,
            )

        self.assertEqual({bucket["currency"] for bucket in result["portfolio"]}, {"USD", "PKR"})
        self.assertTrue(any("partial portfolio, not a complete total" in warning for warning in result["warnings"]))
        self.assertTrue(any("different reporting time zones" in warning for warning in result["warnings"]))
        self.assertTrue(all(bucket.get("top_account") for bucket in result["portfolio"]))


if __name__ == "__main__":
    unittest.main()
