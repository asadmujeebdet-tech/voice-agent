import tempfile
import unittest
from pathlib import Path

from agent.catalog.store import CatalogStore


class FieldCatalogStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = CatalogStore(Path(self.tmp.name) / "fields.sqlite")

    def test_replace_merges_duplicate_admob_fields(self):
        self.store.replace("admob", "pub-test", [
            {"api_name": "DATE", "display_name": "Date", "kind": "dimension",
             "compatible_with": ["network"]},
            {"api_name": "IMPRESSIONS", "display_name": "Impressions", "kind": "metric",
             "compatible_with": ["network"]},
            {"api_name": "DATE", "display_name": "Date", "kind": "dimension",
             "compatible_with": ["mediation"]},
            {"api_name": "IMPRESSIONS", "display_name": "Impressions", "kind": "metric",
             "compatible_with": ["mediation"]},
            {"api_name": "AD_SOURCE", "display_name": "Ad source", "kind": "dimension"},
        ])

        fields = {field["api_name"]: field for field in self.store.fields("admob", "pub-test")}
        self.assertEqual(set(fields), {"DATE", "IMPRESSIONS", "AD_SOURCE"})
        self.assertEqual(fields["DATE"]["compatible_with"], ["network", "mediation"])
        self.assertEqual(fields["IMPRESSIONS"]["kind"], "metric")

    def test_conflicting_duplicate_does_not_destroy_existing_catalog(self):
        original = [{"api_name": "DATE", "display_name": "Date", "kind": "dimension"}]
        self.store.replace("admob", "pub-test", original)

        with self.assertRaisesRegex(ValueError, "Conflicting catalog kinds"):
            self.store.replace("admob", "pub-test", [
                {"api_name": "DATE", "kind": "dimension"},
                {"api_name": "DATE", "kind": "metric"},
            ])

        fields = self.store.fields("admob", "pub-test")
        self.assertEqual(len(fields), 1)
        self.assertEqual(fields[0]["api_name"], "DATE")
        self.assertEqual(fields[0]["kind"], "dimension")


if __name__ == "__main__":
    unittest.main()
