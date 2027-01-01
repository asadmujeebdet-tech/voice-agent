import unittest
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from agent.core import Plan, Resource
from agent.reports import Reports

class FakeGoogle:
    def __init__(self): self.url=""; self.body=None
    def request(self, owner, source, url, body=None):
        self.url=url; self.body=body
        spec=body["reportSpec"]
        return [
            {"header":{"localizationSettings":{"currencyCode":"USD"},"dateRange":spec["dateRange"]}},
            {"row":{"dimensionValues":{
                "DATE":{"value":"20261230"},
                "APP":{"value":"app-1","displayLabel":"App A"},
                "COUNTRY":{"value":"US","displayLabel":"US"},
                "FORMAT":{"value":"banner","displayLabel":"Banner"},
                "PLATFORM":{"value":"Android","displayLabel":"Android"},
                "APP_VERSION_NAME":{"value":"1.2","displayLabel":"1.2"},
                "MEDIATION_GROUP":{"value":"mg-1","displayLabel":"Main group"},
                "AD_SOURCE":{"value":"network-1","displayLabel":"Network One"},
                "AD_SOURCE_INSTANCE":{"value":"instance-1","displayLabel":"Instance A"}},
                "metricValues":{
                    "ESTIMATED_EARNINGS":{"microsValue":"1250000"},
                    "IMPRESSIONS":{"integerValue":"100"},
                    "CLICKS":{"integerValue":"5"},
                    "AD_REQUESTS":{"integerValue":"200"},
                    "MATCHED_REQUESTS":{"integerValue":"150"},
                    "MATCH_RATE":{"doubleValue":"0.75"},
                    "IMPRESSION_CTR":{"doubleValue":"0.05"},
                    "OBSERVED_ECPM":{"microsValue":"12500"},
                    "AD_LOAD_LATENCY":{"doubleValue":"0.25"}}}},
            {"footer":{"warnings":[]}}
        ]

class MediationTests(unittest.TestCase):
    def test_mediation_endpoint_and_breakdown(self):
        google=FakeGoogle()
        resource=Resource(owner="a"*64,source="admob",id="pub-1234567890123456",name="Publisher",zone="UTC",currency="USD")
        plan=Plan(tool="admob",metric="match_rate",group="mediation",period="last7")
        batch=Reports(google).admob(resource,plan,(date(2026,12,24),date(2026,12,30)))
        self.assertTrue(google.url.endswith("/mediationReport:generate"))
        self.assertIn("MEDIATION_GROUP",google.body["reportSpec"]["dimensions"])
        self.assertIn("AD_SOURCE",google.body["reportSpec"]["dimensions"])
        self.assertIn("APP_VERSION_NAME",google.body["reportSpec"]["dimensions"])
        self.assertEqual(batch.rows[0].label,"App A · US · Banner · Android · 1.2 · Main group · Network One · Instance A")
        self.assertEqual(batch.rows[0].values["matched_requests"],150)
        self.assertEqual(batch.rows[0].values["ad_load_latency"],Decimal("0.25"))
        self.assertEqual(batch.rows[0].values["impression_ctr"],5)

if __name__ == "__main__": unittest.main()
