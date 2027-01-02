import unittest
from unittest.mock import patch
import json
from types import SimpleNamespace

from agent.core import Plan, Problem, Resource
from agent.intelligence.calculations import cross_source_financial_difference, same_metric_change
from agent.intelligence.evidence import Evidence
from agent.intelligence.multi_graph import AnalyticsGraph
from agent.intelligence.request import AnalyticsRequest
from agent.intelligence.semantic_registry import infer_source_hint, is_compound_question, metric_mentions
from agent.planner import Planner, Registry


class SemanticRegistryTests(unittest.TestCase):
    def test_detects_explicit_cross_source_metrics(self):
        question = "Compare AdMob earnings with Google Ads spend last month"
        found = {(x["source"], x["metric"]) for x in metric_mentions(question)}
        self.assertIn(("admob", "revenue"), found)
        self.assertIn(("ads", "spend"), found)
        self.assertTrue(is_compound_question(question))

    def test_does_not_promote_one_metric_to_compound_request(self):
        self.assertFalse(is_compound_question("Show AdMob earnings last month"))

    def test_generic_metric_alias_uses_nearest_source(self):
        question = "Compare AdMob earnings with Google Ads clicks"
        found = {(x["source"], x["metric"]) for x in metric_mentions(question)}
        self.assertEqual(found, {("admob", "revenue"), ("ads", "clicks")})

    def test_key_events_are_not_misread_as_all_events(self):
        found = {(x["source"], x["metric"]) for x in metric_mentions("Show key events in GA4")}
        self.assertEqual(found, {("ga4", "key_events")})

    def test_admob_ad_clicks_are_not_misclassified_as_google_ads(self):
        found = {
            (x["source"], x["metric"])
            for x in metric_mentions("Show AdMob ad clicks")
        }
        self.assertEqual(found, {("admob", "clicks")})

    def test_ad_impressions_follow_the_named_source(self):
        google = {
            (x["source"], x["metric"])
            for x in metric_mentions("Show Google Ads ad impressions")
        }
        admob = {
            (x["source"], x["metric"])
            for x in metric_mentions("Show AdMob ad impressions")
        }
        self.assertEqual(google, {("ads", "impressions")})
        self.assertEqual(admob, {("admob", "impressions")})

    def test_selected_source_resolves_compound_generic_metrics(self):
        found = {
            (x["source"], x["metric"])
            for x in metric_mentions("Show clicks and impressions", "admob")
        }
        self.assertEqual(found, {("admob", "clicks"), ("admob", "impressions")})

    def test_available_connectors_resolve_different_metrics_to_different_sources(self):
        found = {
            (x["source"], x["metric"])
            for x in metric_mentions(
                "Compare active users with ad spend",
                available_sources={"ga4", "ads", "admob"},
            )
        }
        self.assertEqual(found, {("ga4", "users"), ("ads", "spend")})
        self.assertTrue(
            is_compound_question(
                "Compare active users with ad spend",
                available_sources={"ga4", "ads", "admob"},
            )
        )

    def test_unique_common_source_can_be_inferred_from_metric_combination(self):
        self.assertEqual(
            infer_source_hint("Compare spend and clicks", {"ads", "admob"}),
            "ads",
        )


class AnalyticsRequestTests(unittest.TestCase):
    def request(self):
        return AnalyticsRequest(
            intent="cross_source_analysis",
            language="en",
            tasks=[
                {"plan": Plan(tool="admob", metric="revenue")},
                {"plan": Plan(tool="ads", metric="spend")},
            ],
            analysis=["compare"],
        )

    def resource(self, source, identifier):
        return Resource(
            owner="owner",
            source=source,
            id=identifier,
            name=f"{source} account",
            zone="UTC",
            currency="USD",
        )

    def test_rejects_realtime_mixed_with_historical_sources(self):
        with self.assertRaises(ValueError):
            AnalyticsRequest(
                intent="cross_source_analysis",
                tasks=[
                    {"plan": Plan(tool="realtime", metric="users", period="now")},
                    {"plan": Plan(tool="ads", metric="spend")},
                ],
            )

    def test_langgraph_executes_only_authorized_source_readers_and_returns_evidence(self):
        graph = AnalyticsGraph()
        resources = {
            "admob": [self.resource("admob", "pub-1234567890123456")],
            "ads": [self.resource("ads", "123")],
        }
        def reader(registry, plan, resource, cache, ttl):
            value = "125.50" if plan.tool == "admob" else "40.00"
            return {
                "answer": f"{plan.tool} verified result",
                "resource": resource.name,
                "id": resource.id,
                "zone": resource.zone,
                "currency": resource.currency,
                "range": "2026-12-01 – 2026-12-31",
                "fetched": "2027-01-02T00:00:00+00:00",
                "cards": [{"key": plan.metric, "exact": value, "value": value}],
                "warnings": [],
            }
        with patch("agent.intelligence.multi_graph._run_portfolio_resource", side_effect=reader) as tool:
            result = graph.run(self.request(), resources, Registry())
        self.assertEqual(tool.call_count, 2)
        self.assertEqual(len(result["evidence"]), 2)
        self.assertIn("AdMob", result["answer"])
        self.assertIn("Google Ads", result["answer"])
        self.assertEqual(result["evidence"][0]["value"], "125.50")
        self.assertEqual(result["plan"]["metric"], "revenue")
        self.assertEqual(len(result["multi_tasks"]), 2)

    def test_rejects_missing_authorized_resource(self):
        with self.assertRaises(Problem):
            AnalyticsGraph().run(
                self.request(),
                {"admob": [self.resource("admob", "pub-1234567890123456")]},
                Registry(),
            )



class StructuredPlannerTests(unittest.TestCase):
    class Response:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return self

        def json(self):
            return self.payload

    class Client:
        def __init__(self, content):
            self.content = content

        def get(self, _url, timeout=2):
            return StructuredPlannerTests.Response({
                "models": [{"name": "qwen3:4b"}]
            })

        def post(self, _url, json=None):
            return StructuredPlannerTests.Response({
                "message": {"content": self.content}
            })

    def payload(self, extra=False):
        tasks = [
            {"plan": {"tool": "admob", "metric": "revenue", "period": "last_month"}},
            {"plan": {"tool": "ads", "metric": "spend", "period": "last_month"}},
        ]
        if extra:
            tasks.append({"plan": {"tool": "ga4", "metric": "users", "period": "last_month"}})
        return json.dumps({
            "intent": "cross_source_analysis",
            "language": "en",
            "tasks": tasks,
            "analysis": ["compare"],
            "entities": {},
        })

    def test_qwen_structured_request_is_validated(self):
        planner = Planner(
            SimpleNamespace(model="qwen3:4b", threads=4),
            client=self.Client(self.payload()),
        )
        request = planner.plan_analytics(
            "Compare AdMob earnings with Google Ads spend last month"
        )
        self.assertEqual(
            {(x.plan.tool, x.plan.metric) for x in request.tasks},
            {("admob", "revenue"), ("ads", "spend")},
        )

    def test_qwen_cannot_add_an_unrequested_metric(self):
        planner = Planner(
            SimpleNamespace(model="qwen3:4b", threads=4),
            client=self.Client(self.payload(extra=True)),
        )
        with self.assertRaises(Problem):
            planner.plan_analytics(
                "Compare AdMob earnings with Google Ads spend last month"
            )


class EvidenceCalculationTests(unittest.TestCase):
    def test_same_metric_period_change_is_deterministic(self):
        item = Evidence(
            source="ads",
            metric="spend",
            resource="Ads",
            resource_id="123",
            timezone="UTC",
            currency="USD",
            date_range="current period",
            fetched_at="now",
            value="120",
            prior_value="100",
        )
        result = same_metric_change([item])
        self.assertEqual(result["delta"], "20")
        self.assertEqual(result["percent_change"], "20.0")

    def test_unavailable_metric_is_not_converted_to_zero(self):
        from agent.intelligence.evidence import build_evidence
        plan = Plan(tool="admob", metric="revenue")
        resource = Resource(
            owner="owner",
            source="admob",
            id="pub-1234567890123456",
            name="AdMob account",
            zone="UTC",
            currency="USD",
        )
        with self.assertRaises(Problem):
            build_evidence(
                plan,
                [resource],
                {"answer": "No metric value", "cards": [{"key": "revenue", "value": "—"}], "warnings": []},
            )

    def test_cross_source_revenue_and_cost_are_never_subtracted(self):
        evidence = [
            Evidence(source="admob", metric="revenue", resource="A", resource_id="1", timezone="UTC", currency="USD", date_range="", fetched_at="", value="100"),
            Evidence(source="ads", metric="spend", resource="B", resource_id="2", timezone="UTC", currency="USD", date_range="", fetched_at="", value="50"),
        ]
        result = cross_source_financial_difference(evidence)
        self.assertFalse(result["available"])
        self.assertIn("different measures", result["reason"])


if __name__ == "__main__":
    unittest.main()
