import unittest
import tempfile
from datetime import date
from pathlib import Path
from unittest.mock import patch
from agent.core import Plan, Resource
from agent.cache import ReportCache
import agent.portfolio as portfolio

class CrossSourcePortfolioTests(unittest.TestCase):
    def test_yesterday_cache_key_changes_after_midnight(self):
        resource = Resource(owner="a"*64, source="ga4", id="123", name="GA", zone="UTC", currency="USD")
        plan = Plan(tool="ga4", metric="revenue", period="yesterday")
        before = portfolio.portfolio_cache_key(resource, plan, today=date(2026, 12, 30))
        after = portfolio.portfolio_cache_key(resource, plan, today=date(2026, 12, 31))
        self.assertNotEqual(before, after)

    def test_portfolio_reuses_cache_and_keeps_original_fetch_time(self):
        resource = Resource(owner="a"*64, source="ga4", id="123", name="GA", zone="UTC", currency="USD")
        plan = Plan(tool="ga4", metric="revenue", period="yesterday")
        original_fetch = "2026-12-30T10:15:00+00:00"
        report = {"cards":[{"key":"revenue","value":"12.00 USD"}],"warnings":[],"fetched":original_fetch,"range":"yesterday"}
        with tempfile.TemporaryDirectory() as tmp:
            cache = ReportCache(Path(tmp) / "portfolio.sqlite3")
            with patch.object(portfolio, "run", return_value=report) as fetch:
                first = portfolio.report_portfolio(object(), plan, [resource], cache=cache)
                second = portfolio.report_portfolio(object(), plan, [resource], cache=cache)
            self.assertEqual(fetch.call_count, 1)
            account = second["portfolio"][0]["accounts"][0]
            self.assertEqual(account["fetched"], original_fetch)
            self.assertEqual(second["fetched"], original_fetch)

    def test_sources_are_kept_separate(self):
        resources=[
            Resource(owner="a"*64,source="ga4",id="123",name="GA",zone="UTC",currency="USD"),
            Resource(owner="b"*64,source="admob",id="pub-1234567890123456",name="Mob",zone="UTC",currency="USD"),
            Resource(owner="c"*64,source="ads",id="456",name="Ads",zone="UTC",currency="EUR"),
        ]
        calls=[]
        def fake_report(registry,plan,items):
            calls.append((plan.tool,plan.metric,[x.source for x in items]))
            return {"portfolio":[{"currency":items[0].currency,"accounts":[],"cards":[],"source":plan.tool}],"warnings":[]}
        with patch.object(portfolio,"report_portfolio",side_effect=fake_report):
            result=portfolio.report_cross_source(object(),resources,Plan(tool="ga4",metric="revenue"))
        self.assertEqual({x[0] for x in calls},{"ga4","admob","ads"})
        self.assertEqual({x[1] for x in calls},{"revenue","spend"})
        self.assertEqual(len(result["portfolio"]),3)
        self.assertTrue(any("not added together" in w for w in result["warnings"]))

if __name__ == "__main__": unittest.main()
