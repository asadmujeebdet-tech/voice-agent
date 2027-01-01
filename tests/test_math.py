from decimal import Decimal as D
from unittest import TestCase
from unittest.mock import Mock

from agent.analytics import aggregate, analyze, change, outlier, run
from agent.core import Plan, Problem
from agent.language import KEYS, WORDS
from agent.reports import Batch, Row

from .test_google import WINDOW, account


def row(day, name, v):
    return Row("2026-12-" + day, name, name, {"revenue": D(v)})


class Maths(TestCase):
    def test_ratios(self):
        rows = [
            Row(
                "",
                "",
                "",
                dict(
                    clicks=D(c),
                    impressions=D(i),
                    spend=D(s),
                    interactions=D(a),
                    conversions=D(b),
                ),
            )
            for c, i, s, a, b in [(1, 10, 2, 2, 1), (3, 90, 4, 8, 2)]
        ]
        r = aggregate(rows)
        self.assertEqual((r["cpc"], r["ctr"], r["conversion_rate"]), (D("1.5"), 4, 30))
        self.assertIsNone(change(D(3), D(0))[1])
        self.assertEqual(change(D(3), D(2)), (1, 50))
        self.assertIsNone(
            aggregate([Row("", "", "", dict(clicks=D(0), impressions=D(0)))])["ctr"]
        )

    def test_baseline(self):
        self.assertTrue(outlier(list(map(D, [1, 2, 3, 4, 5, 6, 7])), D(80)))
        self.assertFalse(outlier([D(1)] * 7, D(1)))
        self.assertIsNone(outlier([D(2)] * 6, D(2)))

    def test_rank(self):
        for s in WORDS.values():
            self.assertEqual(len(s.split("|")), len(KEYS))
        reg = Mock()
        reg.read.return_value = Batch("USD", [row("01", "A", "2"), row("02", "B", "3")])
        p = Plan(
            tool="admob",
            group="app",
            period="custom",
            start="2026-12-01",
            end="2026-12-02",
            action="rank",
            language="ur",
        )
        with __import__("unittest").mock.patch(
            "agent.analytics.periods", return_value=(WINDOW, None)
        ):
            res = run(reg, p, account("admob"))
        self.assertEqual(res["cards"][0]["value"], "5 USD")
        self.assertEqual(res["ranking"][0]["name"], "B")
        self.assertIn("آمدنی", res["answer"])
        self.assertEqual(res["series"][1]["change"], "50%")
        with self.assertRaises(Problem):
            analyze(Batch("PKR"), account("admob"), p, WINDOW)
