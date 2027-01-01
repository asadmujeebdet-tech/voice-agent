import unittest
from datetime import date

from agent.core import Plan, Problem, periods


class Dates(unittest.TestCase):
    def test_leap(self):
        a, b = periods(
            Plan(tool="ga4", period="last_month", compare="month"),
            "UTC",
            date(2024, 3, 17),
        )
        self.assertEqual(a, (date(2024, 2, 1), date(2024, 2, 29)))
        self.assertEqual(b, (date(2024, 1, 1), date(2024, 1, 31)))

    def test_windows(self):
        for days in (7, 28, 30):
            a, b = periods(
                Plan(tool="ga4", period=f"last{days}", compare="previous"), "UTC"
            )
            self.assertEqual((a[0] - b[0]).days, days)
        with self.assertRaises(Problem):
            periods(
                Plan(tool="ga4", period="custom", start="2099-01-01", end="2099-01-02"),
                "UTC",
            )

    def test_validation(self):
        for x in [
            dict(tool="bad"),
            dict(tool="ads"),
            dict(tool="admob", group="campaign"),
            dict(tool="ga4", sql=""),
            dict(tool="ga4", period="custom", start="2026-02-30"),
        ]:
            with self.assertRaises(ValueError):
                Plan(**x)
