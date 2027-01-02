"""Synthetic Google REST fixtures only."""

import json
import unittest
from datetime import date
from unittest.mock import Mock

import httpx

from agent.core import Plan, Problem, Resource, Settings
from agent.google import Google

WINDOW = (date(2026, 12, 1), date(2026, 12, 2))


def client(fn):
    auth = Mock()
    auth.access.return_value = "fixture"
    auth.vault.get.return_value = "fixture"
    return Google(auth, Settings(ads_developer_token="fixture-token"), httpx.Client(transport=httpx.MockTransport(fn)))


def account(source):
    return Resource(
        owner="a",
        source=source,
        id="pub-1234567890123456" if source == "admob" else "123",
        name="Fixture",
        zone="Asia/Karachi",
        currency="USD",
    )


class Discovery(unittest.TestCase):
    def test_all(self):
        def reply(req):
            url = req.url.path
            if "googleads.googleapis.com" in req.url.host:
                self.assertEqual(req.headers["developer-token"], "fixture-token")
            else:
                self.assertNotIn("developer-token", req.headers)
            if url.endswith("accountSummaries"):
                data = {
                    "accountSummaries": [
                        {"propertySummaries": [{"property": "properties/123"}]}
                    ]
                }
            elif url.endswith("properties/123"):
                data = {"timeZone": "UTC", "currencyCode": "USD", "displayName": "Shop"}
            elif url.endswith("accounts"):
                data = {
                    "account": [
                        {
                            "reportingTimeZone": "UTC",
                            "publisherId": "pub-1234567890123456",
                            "currencyCode": "EUR",
                        }
                    ]
                }
            elif url.endswith("listAccessibleCustomers"):
                data = {"resourceNames": ["customers/42"]}
            elif "FROM customer_client" not in json.loads(req.content)["query"]:
                data = {"results": [{"customer": {"manager": True}}]}
            else:
                data = {
                    "results": [
                        {
                            "customerClient": {
                                "id": "17",
                                "status": "ENABLED",
                                "currencyCode": "PKR",
                                "timeZone": "Asia/Karachi",
                            }
                        }
                    ]
                }
            return httpx.Response(200, json=data)

        items, errors = client(reply).discover("a")
        self.assertEqual(errors, [])
        self.assertEqual([r.currency for r in items], ["USD", "EUR", "PKR"])
        self.assertEqual(items[-1].manager, "42")

    def test_denied(self):
        items, errors = client(
            lambda req: httpx.Response(403, json={"error": {"message": "hidden"}})
        ).discover("b")
        self.assertFalse(items)
        self.assertIn("403", errors[0])
        self.assertNotIn("hidden", str(errors))


from agent.reports import Reports


class AnalyticsAPI(unittest.TestCase):
    def test_unique(self):
        def handler(req):
            daily = json.loads(req.content)["dimensions"]
            rows = (
                [
                    {
                        "dimensionValues": [{"value": d}],
                        "metricValues": [{"value": "8"}],
                    }
                    for d in ("20261201", "20261202")
                ]
                if daily
                else [{"metricValues": [{"value": "11"}]}]
            )
            return httpx.Response(200, json={"rows": rows})

        batch = Reports(client(handler)).ga4(
            account("ga4"), Plan(tool="ga4", metric="users"), WINDOW
        )
        self.assertEqual(batch.totals[0].values["users"], 11)
        self.assertEqual(len(batch.rows), 2)

    def test_live(self):
        def handler(req):
            self.assertTrue(req.url.path.endswith(":runRealtimeReport"))
            self.assertNotIn("dateRanges", json.loads(req.content))
            return httpx.Response(
                200, json={"rows": [{"metricValues": [{"value": "9"}]}]}
            )

        self.assertEqual(
            Reports(client(handler))
            .ga4(
                account("ga4"),
                Plan(tool="realtime", metric="events", period="now"),
                None,
            )
            .rows[0]
            .values["events"],
            9,
        )



    def test_ads_requires_developer_token(self):
        auth = Mock()
        auth.access.return_value = "fixture"
        google = Google(auth, Settings(), httpx.Client(transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={})
        )))
        with self.assertRaisesRegex(Problem, "developer token"):
            google.request("owner", "ads", "https://googleads.googleapis.com/v26/customers/123/googleAds:search", body={"query": "SELECT customer.id FROM customer"})

class Network(unittest.TestCase):
    def test_micros(self):
        payload = [
            {"header": {}},
            {
                "row": {
                    "dimensionValues": {
                        "DATE": {"value": "20261201"},
                        "APP": {"value": "a", "displayLabel": "Test"},
                    },
                    "metricValues": {
                        "ESTIMATED_EARNINGS": {"microsValue": "1250000"},
                        "CLICKS": {"integerValue": "0"},
                        "IMPRESSIONS": {"integerValue": "8"},
                    },
                }
            },
            {"footer": {}},
        ]

        def reply(req):
            self.assertEqual(
                json.loads(req.content)["reportSpec"]["localizationSettings"][
                    "currencyCode"
                ],
                "USD",
            )
            return httpx.Response(200, json=payload)

        def get():
            return Reports(client(reply)).admob(
                account("admob"), Plan(tool="admob", group="app"), WINDOW
            )

        self.assertEqual(get().rows[0].values["revenue"], 1.25)
        payload[0]["header"] = {"localizationSettings": {"currencyCode": "EUR"}}
        with self.assertRaises(Problem):
            get()
        payload.pop()
        with self.assertRaises(Problem):
            get()


class Ads(unittest.TestCase):
    def test_query(self):
        def reply(req):
            self.assertEqual(req.headers["login-customer-id"], "55")
            self.assertEqual(req.headers["developer-token"], "fixture-token")
            body = json.loads(req.content)
            self.assertNotIn("user-input", body["query"])
            if "pageToken" in body:
                return httpx.Response(200, json={})
            return httpx.Response(
                200,
                json={
                    "nextPageToken": "b",
                    "results": [
                        {
                            "customer": {
                                "currencyCode": "USD",
                                "timeZone": "Asia/Karachi",
                            },
                            "campaign": {"id": "1", "name": "X"},
                            "segments": {"date": "2026-12-01"},
                            "metrics": {
                                "costMicros": "500000",
                                "conversions": "0.5",
                                "clicks": "3",
                                "impressions": "400",
                                "interactions": "4",
                            },
                        }
                    ],
                },
            )

        r = account("ads")
        r.manager = "55"

        def get(group):
            return Reports(client(reply)).ads(
                r,
                Plan(tool="ads", metric="spend", match="user-input", group=group),
                WINDOW,
            )

        self.assertEqual(get("campaign").rows[0].values["spend"], 0.5)
        self.assertFalse(get("app").rows)


class Metadata(unittest.TestCase):
    def test_ga4_field_metadata_uses_analytics_data_api(self):
        def reply(req):
            self.assertEqual(req.url.host, "analyticsdata.googleapis.com")
            self.assertEqual(req.url.path, "/v1beta/properties/123/metadata")
            return httpx.Response(200, json={"metrics": [], "dimensions": []})
        self.assertEqual(client(reply).ga4_metadata("a", "123"), {"metrics": [], "dimensions": []})
