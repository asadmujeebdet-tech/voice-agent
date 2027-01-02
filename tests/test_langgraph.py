import unittest
from unittest.mock import patch

from agent.core import Plan, Problem, Resource
from agent.intelligence.graph import ReportGraph
from agent.planner import Registry


class LangGraphReportingTools(unittest.TestCase):
    def setUp(self):
        self.graph = ReportGraph()
        self.registry = Registry()

    def resource(self, source):
        return Resource(
            owner="owner",
            source=source,
            id="123",
            name="Example account",
            zone="UTC",
            currency="USD",
        )

    def test_routes_each_source_to_its_read_only_report_reader(self):
        cases = (
            ("ga4", "ga4", "users"),
            ("ads", "ads", "spend"),
            ("admob", "admob", "revenue"),
            ("realtime", "ga4", "users"),
        )
        for tool, resource_source, metric in cases:
            with self.subTest(tool=tool):
                plan = Plan(tool=tool, metric=metric, period="now" if tool == "realtime" else "last7")
                resource = self.resource(resource_source)
                with patch(
                    "agent.intelligence.graph._run_portfolio_resource",
                    return_value={"answer": "verified"},
                ) as reader:
                    result = self.graph.run(
                        plan, resource, self.registry, None, 1800, "user@example.invalid"
                    )
                reader.assert_called_once_with(
                    self.registry,
                    plan,
                    resource,
                    None,
                    1800,
                )
                self.assertEqual(result["answer"], "verified")
                self.assertEqual(result["identity"], "user@example.invalid")

    def test_rejects_mismatched_authorized_resource(self):
        with self.assertRaises(Problem):
            self.graph.run(
                Plan(tool="ads", metric="spend"),
                self.resource("ga4"),
                self.registry,
                None,
                1800,
            )

    def test_rejects_unsupported_tool(self):
        with self.assertRaises(Problem):
            self.graph.run(
                Plan(tool="clarify"),
                self.resource("ga4"),
                self.registry,
                None,
                1800,
            )


if __name__ == "__main__":
    unittest.main()
