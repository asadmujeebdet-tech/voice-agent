import unittest
from agent.router import fast_plan


class FastRouting(unittest.TestCase):
    def test_common_questions(self):
        cases=[
          ("What did we spend yesterday?","ads","spend","yesterday"),
          ("AdMob earnings last month","admob","revenue","last_month"),
          ("Google Ads clicks today","ads","clicks","today"),
          ("Rank top campaigns by cost last week","ads","spend","last_week"),
        ]
        for question,tool,metric,period in cases:
            p=fast_plan(question)
            self.assertIsNotNone(p)
            self.assertEqual((p.tool,p.metric,p.period),(tool,metric,period))

    def test_write_requests_never_route(self):
        self.assertEqual(fast_plan("Increase campaign budget by 20%")["unsupported"],"write")

    def test_ambiguous_question_uses_model(self):
        self.assertIsNone(fast_plan("How are ads doing?"))
        self.assertIsNone(fast_plan("How much revenue did we earn yesterday?"))

    def test_roman_urdu_fast_path_keeps_detected_language(self):
        p = fast_plan("kal AdMob ki kamai")
        self.assertIsNotNone(p)
        self.assertEqual(p.tool, "admob")
        self.assertEqual(p.metric, "revenue")
        self.assertEqual(p.period, "yesterday")
        self.assertEqual(p.language, "ur")

    def test_unparsed_explicit_period_routes_to_clarification(self):
        for question in (
            "Google Ads spend in November",
            "Google Ads spend for last 90 days",
            "Google Ads spend کل",
            "How much revenue in November",
        ):
            plan = fast_plan(question)
            self.assertIsNotNone(plan)
            self.assertEqual(plan.tool, "clarify")

    def test_comparison_and_campaign_filter_are_preserved(self):
        p = fast_plan("Compare Google Ads spend for campaign Alpha last week compared with last week")
        self.assertIsNotNone(p)
        self.assertEqual(p.compare, "week")
        self.assertEqual(p.group, "campaign")
        self.assertEqual(p.match, "Alpha")

    def test_app_filter_is_preserved(self):
        p = fast_plan("Google Ads spend for app Speed Test yesterday")
        self.assertIsNotNone(p)
        self.assertEqual(p.group, "app")
        self.assertEqual(p.metric, "spend")
        self.assertEqual(p.match, "Speed Test")

    def test_lowest_and_bottom_set_low_order(self):
        for phrase in ("lowest campaigns", "bottom campaigns"):
            p = fast_plan("Google Ads spend " + phrase + " last week")
            self.assertIsNotNone(p)
            self.assertEqual(p.order, "low")

    def test_unknown_meaningful_qualifiers_handoff_to_planner(self):
        for question in (
            "Google Ads spend yesterday on mobile",
            "Google Ads spend last week by device type",
        ):
            self.assertIsNone(fast_plan(question))

    def test_unrecognized_filter_detail_hands_off_to_planner(self):
        self.assertIsNone(fast_plan("Google Ads spend yesterday for the campaign that performed badly in Lahore"))


if __name__ == "__main__":
    unittest.main()
