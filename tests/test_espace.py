import tempfile
import unittest
from pathlib import Path

from ios_ia import espace
from ios_ia.actions import ActionBroker
from ios_ia.models import ActionRequest
from ios_ia.planners import RuleBasedPlanner


class EspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.folder = base / "espace"
        self.connexions = base / "connexions"
        self.source = base / "photo.jpg"
        self.source.write_bytes(b"img")
        self.opened, self.launched = [], []
        self.broker = ActionBroker(
            execute=True, espace_folder=self.folder, connexions_folder=self.connexions,
            file_opener=lambda path: self.opened.append(path.name),
            connexion_launcher=lambda c: self.launched.append(c["nom"]),
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_copies_without_overwrite(self):
        first = espace.add_to_espace(self.source, self.folder)
        second = espace.add_to_espace(self.source, self.folder)
        self.assertTrue(self.source.exists())
        self.assertEqual([first.name, second.name], ["photo.jpg", "photo (2).jpg"])
        self.assertEqual(espace.list_espace(self.folder)[0]["kind"], "image")

    def test_item_is_confined(self):
        espace.add_to_espace(self.source, self.folder)
        self.assertIsNone(espace.espace_item("../photo.jpg", self.folder))
        self.assertIsNone(espace.espace_item("..", self.folder))
        self.assertIsNotNone(espace.espace_item("photo.jpg", self.folder))

    def test_open_espace(self):
        espace.add_to_espace(self.source, self.folder)
        result = self.broker.dispatch(ActionRequest("open_espace", {"name": "photo.jpg"}))
        self.assertTrue(result.ok)
        self.assertEqual(self.opened, ["photo.jpg"])

    def test_scripts_are_never_opened(self):
        script = Path(self.tmp.name) / "piege.sh"
        script.write_text("echo hi")
        espace.add_to_espace(script, self.folder)
        result = self.broker.dispatch(ActionRequest("open_espace", {"name": "piege.sh"}))
        self.assertFalse(result.ok)
        self.assertEqual(self.opened, [])

    def test_connexion_by_name_only(self):
        espace.add_connexion("Mon Studio", "/bin/sh", "test", self.connexions)
        result = self.broker.dispatch(ActionRequest("use_connexion", {"name": "mon studio"}))
        self.assertTrue(result.ok)
        self.assertEqual(self.launched, ["Mon Studio"])
        refused = self.broker.dispatch(ActionRequest("use_connexion", {"name": "x", "commande": "rm"}))
        self.assertFalse(refused.ok)
        unknown = self.broker.dispatch(ActionRequest("use_connexion", {"name": "inconnue"}))
        self.assertFalse(unknown.ok)

    def test_rules_planner(self):
        planner = RuleBasedPlanner()
        request = planner.plan("ouvre-la\n[Fichiers joints dans Mon espace : photo.jpg (image)]")
        self.assertEqual((request.name, request.arguments), ("open_espace", {"name": "photo.jpg"}))
        request = planner.plan("lance ma connexion studio")
        self.assertEqual((request.name, request.arguments), ("use_connexion", {"name": "studio"}))


if __name__ == "__main__":
    unittest.main()
