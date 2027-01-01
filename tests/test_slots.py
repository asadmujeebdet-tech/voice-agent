import unittest
from agent.slots import extract_slots, match_account, has_period_mention
from agent.dialogue import Dialogue


class SlotTests(unittest.TestCase):
    def test_urdu_and_punjabi_periods(self):
        self.assertEqual(extract_slots("پچھلے ہفتے کی AdMob کمائی")["period"], "last_week")
        self.assertEqual(extract_slots("ਪਿਛਲੇ ਹਫ਼ਤੇ Google Ads ਦਾ ਖਰਚਾ")["metric"], "spend")

    def test_explicit_period_detection(self):
        self.assertTrue(has_period_mention("show spend yesterday"))
        self.assertTrue(has_period_mention("پچھلے ہفتے کی کمائی"))
        self.assertFalse(has_period_mention("show my ad spend"))

    def test_source_and_metric(self):
        slots=extract_slots("Show Google Ads spend last 30 days")
        self.assertEqual((slots["source"],slots["metric"],slots["period"]),("ads","spend","last30"))

    def test_ambiguous_fuzzy_account_fails_closed(self):
        self.assertIsNone(match_account("alpha",["Alpha One","Alpha Two"]))
        self.assertEqual(match_account("alph one",["Alpha One","Beta"]), "Alpha One")

    def test_unparsed_named_period_never_defaults_to_last7(self):
        for question in (
            "Google Ads spend for November",
            "Google Ads spend for last 90 days",
        ):
            slots = extract_slots(question)
            self.assertEqual(slots["period"], "")
            self.assertTrue(has_period_mention(question))

    def test_urdu_clicks_are_not_yesterday(self):
        slots = extract_slots("کلکس")
        self.assertEqual(slots["metric"], "clicks")
        self.assertEqual(slots["period"], "")

    def test_urdu_kal_total_context_is_not_a_date(self):
        slots = extract_slots("کل مجموعی کمائی")
        self.assertEqual(slots["period"], "")
        self.assertFalse(slots["period_ambiguous"])
        self.assertFalse(has_period_mention("کل مجموعی کمائی"))

    def test_urdu_kal_uses_context_or_stays_ambiguous(self):
        self.assertEqual(extract_slots("کل کی کمائی")["period"], "yesterday")
        ambiguous = extract_slots("کل کمائی")
        self.assertEqual(ambiguous["period"], "")
        self.assertTrue(ambiguous["period_ambiguous"])


class DialogueTests(unittest.TestCase):
    def test_bounded_slots_and_expiry_shape(self):
        d=Dialogue()
        d.begin("s","How much did we earn?")
        d.clarify("s","source")
        d.answer("s","admob")
        self.assertEqual(d.state("s").slots["source"],"admob")
        self.assertEqual(d.state("s").pending,"")
        d.clarify("s","account")
        self.assertEqual(d.state("s").pending,"account")
        d.clear("s")
        self.assertNotIn("s",d.sessions)


if __name__ == "__main__":
    unittest.main()
