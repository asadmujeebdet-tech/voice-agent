import tempfile
import unittest
from pathlib import Path

from agent.catalog import AccountCatalog
from agent.core import Resource
from agent.prefetch import PrefetchScheduler


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.resources = [
            Resource(
                owner="a" * 64,
                source="ads",
                id="1234567890",
                name="Brand Campaigns",
                zone="Asia/Karachi",
                currency="PKR",
            ),
            Resource(
                owner="b" * 64,
                source="admob",
                id="pub-1234567890123456",
                name="Gaming Publisher",
                zone="Asia/Karachi",
                currency="USD",
            ),
        ]

    def test_aliases_and_groups_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AccountCatalog(Path(tmp) / "catalog.json")
            saved = catalog.save(
                {self.resources[0].key: {"en": "Brand account", "ur": "برانڈ", "ur-Latn": "Brand khata", "pa-Shahmukhi": "برانڈ کھاتا"}},
                {"Pakistan clients": [self.resources[0].key, self.resources[1].key]},
                self.resources,
            )
            self.assertEqual(saved["groups"]["Pakistan clients"], [
                self.resources[0].key, self.resources[1].key
            ])
            self.assertEqual(
                catalog.match_alias("show Brand account spend", "en", self.resources),
                self.resources[0],
            )
            self.assertEqual(
                catalog.match_alias("Brand khata ka kharcha", "ur", self.resources),
                self.resources[0],
            )
            self.assertEqual(
                catalog.match_alias("برانڈ کھاتا", "ur", self.resources),
                self.resources[0],
            )
            self.assertEqual(
                [r.key for r in catalog.resources_for_group("group:Pakistan clients", self.resources)],
                [r.key for r in self.resources],
            )

    def test_rejects_group_members_not_in_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AccountCatalog(Path(tmp) / "catalog.json")
            with self.assertRaises(Exception):
                catalog.save({}, {"Unknown": ["not-a-resource"]}, self.resources)


class AdaptivePrefetchTests(unittest.TestCase):
    def test_interval_grows_with_account_count(self):
        self.assertEqual(PrefetchScheduler.interval_for_accounts(1, 30), 30)
        self.assertEqual(PrefetchScheduler.interval_for_accounts(20, 30), 60)
        self.assertEqual(PrefetchScheduler.interval_for_accounts(40, 30), 120)


if __name__ == "__main__":
    unittest.main()
