import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ios_ia import annuler, magie
from ios_ia.actions import ActionBroker, MemoryAppearanceStore
from ios_ia.models import ActionRequest
from ios_ia.permissions import PermissionPolicy
from ios_ia.service import SystemService


class HomeDir:
    """Un dossier jetable DANS le dossier perso (/tmp reste écrivable dans la cage)."""

    def __enter__(self):
        self.path = Path(tempfile.mkdtemp(prefix=".ios-ia-test-", dir=Path.home()))
        return self.path

    def __exit__(self, *exc):
        shutil.rmtree(self.path, ignore_errors=True)


@unittest.skipUnless(magie.cage_tool(), "bubblewrap absent")
class CageTests(unittest.TestCase):
    def test_green_cannot_write(self):
        with HomeDir() as base:
            ok, out = magie.run(f"touch {base}/x", cage={"ok": True, "ecrit": [], "reseau": False})
            self.assertFalse(ok)
            self.assertFalse((base / "x").exists())

    def test_orange_writes_only_where_aimed(self):
        with HomeDir() as base:
            (base / "A").mkdir()
            (base / "B").mkdir()
            cmd = f"mkdir {base}/A/nouveau"
            plan = magie.cage_plan(cmd, magie.ORANGE)
            self.assertEqual(plan["ecrit"], [base / "A"])
            ok, _ = magie.run(cmd + f" ; touch {base}/B/pirate", cage=plan)
            self.assertTrue((base / "A" / "nouveau").is_dir())
            self.assertFalse((base / "B" / "pirate").exists())

    def test_network_cut_unless_needed(self):
        argv = magie.cage_argv("ls", magie.cage_plan("ls", magie.GREEN))
        self.assertIn("--unshare-net", argv)
        argv = magie.cage_argv("curl https://x", magie.cage_plan("curl https://x", magie.GREEN))
        self.assertNotIn("--unshare-net", argv)

    def test_labels(self):
        self.assertIn("ne peut rien modifier", magie.cage_label(magie.cage_plan("ls", magie.GREEN)))
        self.assertIn("Sans cage", magie.cage_label(magie.cage_plan("mkdir Test", magie.ORANGE)))
        self.assertIn("Sans cage", magie.cage_label(magie.cage_plan("kill 3", magie.RED)))


class AnnulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"IOS_IA_CONFIG_DIR": self.tmp.name, "XDG_DATA_HOME": self.tmp.name})
        self.env.start()
        path = Path(self.tmp.name) / "permissions.json"
        PermissionPolicy.from_file(path)
        PermissionPolicy.set_permission("run_command", "confirm", path)
        self.service = SystemService(ActionBroker(execute=True, appearance=MemoryAppearanceStore(),
                                                  wallpaper_applier=lambda p: None),
                                     policy=PermissionPolicy.from_file(path))
        self.asked = []

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def yes(self, request):
        self.asked.append(request)
        return True

    def run_cmd(self, cmd):
        return self.service.dispatch(ActionRequest("run_command", {"commande": cmd, "explication": "t"}),
                                     confirm=self.yes, brain="claude")

    def undo(self, confirm=None):
        return self.service.dispatch(ActionRequest("undo_magic", {}), confirm=confirm or self.yes, brain="bouton")

    def test_modified_file_comes_back(self):
        with HomeDir() as base:
            note = base / "note.txt"
            note.write_text("avant")
            result = self.run_cmd(f"echo apres > {note}")
            self.assertTrue(result.ok, result.message)
            self.assertIn("Annulable", self.asked[-1].arguments["_apercu"])
            self.assertIn("↩️ Annuler cette action", result.message)
            self.assertTrue(result.data["annuler"])
            self.assertEqual(note.read_text().strip(), "apres")
            undone = self.undo()
            self.assertTrue(undone.ok, undone.message)
            self.assertEqual(note.read_text(), "avant")
            self.assertEqual(self.asked[-1].name, "undo_magic")

    def test_created_folder_goes_away(self):
        with HomeDir() as base:
            result = self.run_cmd(f"mkdir {base}/Nouveau")
            self.assertTrue((base / "Nouveau").is_dir(), result.message)
            self.assertTrue(self.undo().ok)
            self.assertFalse((base / "Nouveau").exists())
            # Déjà annulé : rien de plus.
            self.assertFalse(self.undo().ok)

    def test_undo_needs_confirmation(self):
        with HomeDir() as base:
            self.run_cmd(f"mkdir {base}/Garde")
            result = self.undo(confirm=lambda r: False)
            self.assertIn("abandonnée", result.message)
            self.assertTrue((base / "Garde").exists())
            r = self.service.dispatch(ActionRequest("undo_magic", {}), confirm=None, brain="bouton")
            self.assertFalse(r.ok)
            self.assertTrue((base / "Garde").exists())

    def test_not_undoable_says_so(self):
        result = self.service.dispatch(ActionRequest("run_command", {"commande": "mkdir RelatifSansChemin",
                                                                     "explication": "t"}),
                                       confirm=lambda r: (self.asked.append(r), False)[1], brain="claude")
        self.assertIn("Pas annulable", self.asked[-1].arguments["_apercu"])
        self.assertIn("annulée", result.message)

    def test_bad_ids(self):
        for bad in ("../../etc", "/etc", ".x", "rien"):
            self.assertFalse(self.service.dispatch(ActionRequest("undo_magic", {"id": bad}), confirm=self.yes,
                                                   brain="bouton").ok)


if __name__ == "__main__":
    unittest.main()


class AnnuleRegleTests(unittest.TestCase):
    def test_words(self):
        from ios_ia.planners import RuleBasedPlanner

        r = RuleBasedPlanner()
        for text in ("annule", "annule ça", "Annule la dernière commande", "annuler"):
            self.assertEqual(r.plan(text).name, "undo_magic", text)
        self.assertNotEqual(r.plan("annule le rangement").name, "undo_magic")
