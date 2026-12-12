import os
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock

from ios_ia import agenda
from ios_ia.actions import ActionBroker
from ios_ia.models import ActionRequest
from ios_ia.planners import RuleBasedPlanner


class AgendaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"XDG_DATA_HOME": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_same_file_as_lexos_gamer(self):
        self.assertTrue(str(agenda.data_file()).endswith("lexos-gaming/agenda.json"))

    def test_add_then_list_through_broker(self):
        broker = ActionBroker(execute=True)
        added = broker.dispatch(ActionRequest("agenda_add", {"titre": "Garage", "jour": "demain",
                                                             "heure": "9 h", "rappel": 30}))
        self.assertTrue(added.ok, added.message)
        tomorrow = date.today() + timedelta(days=1)
        self.assertEqual(agenda.on_day(tomorrow)[0]["reminders"], [30])
        listed = broker.dispatch(ActionRequest("agenda_list", {"jour": "demain"}))
        self.assertIn("09:00 — Garage", listed.message)

    def test_simulation_writes_nothing(self):
        ActionBroker(execute=False).dispatch(ActionRequest("agenda_add", {"titre": "X"}))
        self.assertEqual(agenda.load(), [])

    def test_rules(self):
        request = RuleBasedPlanner().plan("qu'est-ce que j'ai demain ?")
        self.assertEqual((request.name, request.arguments), ("agenda_list", {"jour": "demain"}))


if __name__ == "__main__":
    unittest.main()


class ParseTimeFormatsTests(unittest.TestCase):
    def test_formats_courants(self):
        from ios_ia.agenda import parse_time
        for texte, attendu in (("14 h 30", "14:30"), ("2:30 pm", "14:30"), ("12 am", "00:00"),
                               ("midi", "12:00"), ("9 h", "09:00")):
            self.assertEqual(parse_time(texte), attendu)

    def test_message_clair(self):
        from ios_ia.agenda import parse_time
        with self.assertRaisesRegex(ValueError, "pas comprise"):
            parse_time("abc")
