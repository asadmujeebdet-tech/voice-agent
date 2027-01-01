import unittest
from agent.dialogue import Dialogue

class DialogueTests(unittest.TestCase):
    def test_one_slot_at_a_time(self):
        d=Dialogue()
        d.begin("s","How much revenue did we earn?")
        q=d.clarify("s","account","en",[{"label":"Brand A","value":"a"}])
        self.assertEqual(d.state("s").original,"How much revenue did we earn?")
        self.assertEqual(q["slot"],"account")
        self.assertEqual(q["choices"][0]["value"],"a")
        d.clear("s")
        self.assertNotIn("s",d.sessions)

    def test_at_most_two_questions(self):
        d = Dialogue()
        d.begin("s", "How are ads doing?")
        d.clarify("s", "metric", "en")
        second = d.clarify("s", "period", "en")
        self.assertEqual(second["slot"], "period")
        exhausted = d.clarify("s", "metric", "en")
        self.assertTrue(exhausted["exhausted"])
        self.assertEqual(d.state("s").pending, "")
