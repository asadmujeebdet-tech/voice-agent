import unittest
from agent.core import Resource
from agent.server import resolve_account_followup


class VoiceAccountFollowupTests(unittest.TestCase):
    def setUp(self):
        self.resources = [
            Resource(owner="a"*64, source="ads", id="101", name="Alpha Campaigns", zone="UTC", currency="USD"),
            Resource(owner="b"*64, source="ads", id="102", name="Beta Marketing", zone="UTC", currency="USD"),
            Resource(owner="c"*64, source="ads", id="103", name="Gamma Growth", zone="UTC", currency="USD"),
        ]

    def test_all_accounts_english_urdu_and_roman_urdu(self):
        for phrase in ("all accounts", "all account", "sab accounts", "tamam accounts", "سب اکاؤنٹس", "تمام اکاؤنٹس"):
            self.assertEqual(resolve_account_followup(phrase, self.resources), "__all__")

    def test_second_account_english_urdu_and_roman_urdu(self):
        for phrase in ("the second one", "second", "doosra", "dusra", "دوسرا", "دوسری"):
            self.assertEqual(resolve_account_followup(phrase, self.resources), self.resources[1].key)

    def test_account_name_resolves_to_resource_key(self):
        self.assertEqual(
            resolve_account_followup("Beta Marketing", self.resources),
            self.resources[1].key,
        )

    def test_ambiguous_or_unknown_answer_does_not_guess(self):
        self.assertIsNone(resolve_account_followup("the one that did better", self.resources))


if __name__ == "__main__":
    unittest.main()
