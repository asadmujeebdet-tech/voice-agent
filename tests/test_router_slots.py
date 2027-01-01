import unittest
from agent.router import fast_plan

class FastRouterTests(unittest.TestCase):
    def test_admob_urdu_request(self):
        p=fast_plan("AdMob ki kal ki kamai","ur")
        self.assertEqual((p.tool,p.metric,p.period),("admob","revenue","yesterday"))

    def test_punjabi_ads_request(self):
        p=fast_plan("ਪਿਛਲੇ ਹਫ਼ਤੇ Google Ads ਦਾ ਖਰਚਾ","pa")
        self.assertEqual((p.tool,p.metric,p.period),("ads","spend","last_week"))

    def test_ambiguous_revenue_is_not_guessed(self):
        self.assertIsNone(fast_plan("How much revenue did we make?"))

    def test_write_request_is_refused(self):
        self.assertEqual(fast_plan("Increase campaign budget"),{"unsupported":"write"})

if __name__ == "__main__":
    unittest.main()
