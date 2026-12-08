import os
import tempfile
import unittest
from pathlib import Path

from ios_ia.actions import ActionBroker
from ios_ia.agent import Agent
from ios_ia.apparence import AppearanceStore, MemoryAppearanceStore, normalize_theme
from ios_ia.models import ActionRequest
from ios_ia.planners import RuleBasedPlanner
from ios_ia.service import SystemService
from ios_ia.terminal import Palette, TerminalIA


class FakeApplier:
    def __init__(self, error=None):
        self.calls = []
        self.error = error

    def __call__(self, path):
        self.calls.append(path)
        return self.error


class ThemeTests(unittest.TestCase):
    def test_normalizes_quebec_ways_of_saying_colours(self):
        self.assertEqual(normalize_theme("Bleu ciel"), "bleu-ciel")
        self.assertEqual(normalize_theme("bleu"), "bleu-ciel")
        self.assertEqual(normalize_theme("Mauve"), "violet")
        self.assertEqual(normalize_theme("VERT"), "vert")
        self.assertIsNone(normalize_theme("arc-en-ciel; rm -rf /"))

    def test_set_theme_is_saved_and_shown_in_settings(self):
        broker = ActionBroker()
        result = broker.dispatch(ActionRequest("set_theme", {"theme": "vert"}))
        self.assertTrue(result.ok)
        self.assertEqual(broker.appearance.theme(), "vert")
        settings = broker.dispatch(ActionRequest("show_settings"))
        self.assertIn("Thème : vert", settings.message)

    def test_unknown_theme_is_refused(self):
        broker = ActionBroker()
        result = broker.dispatch(ActionRequest("set_theme", {"theme": "doré"}))
        self.assertFalse(result.ok)
        self.assertEqual(broker.appearance.theme(), "orange")

    def test_store_writes_json_file(self):
        with tempfile.TemporaryDirectory() as folder:
            store = AppearanceStore(Path(folder) / "apparence.json")
            store.set_theme("violet")
            self.assertEqual(AppearanceStore(Path(folder) / "apparence.json").theme(), "violet")

    def test_corrupted_file_falls_back_to_orange(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "apparence.json"
            path.write_text("{pas du json", encoding="utf-8")
            self.assertEqual(AppearanceStore(path).theme(), "orange")

    def test_rules_understand_theme_requests_offline(self):
        planner = RuleBasedPlanner()
        self.assertEqual(
            planner.plan("Mets le thème vert"), ActionRequest("set_theme", {"theme": "vert"})
        )
        self.assertEqual(
            planner.plan("change la couleur en bleu ciel"),
            ActionRequest("set_theme", {"theme": "bleu-ciel"}),
        )


class WallpaperTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        (self.root / "lac.png").write_bytes(b"\x89PNG")
        (self.root / "notes.txt").write_text("pas une image", encoding="utf-8")

    def tearDown(self):
        self.folder.cleanup()

    def broker(self, execute=False, applier=None):
        return ActionBroker(root=self.root, execute=execute, wallpaper_applier=applier)

    def test_simulated_by_default(self):
        applier = FakeApplier()
        result = self.broker(applier=applier).dispatch(
            ActionRequest("set_wallpaper", {"path": "lac.png"})
        )
        self.assertTrue(result.ok)
        self.assertTrue(result.data["simulated"])
        self.assertEqual(applier.calls, [])

    def test_refuses_paths_outside_working_folder(self):
        broker = self.broker(execute=True, applier=FakeApplier())
        for path in ("../lac.png", "/etc/passwd.png", "../../secret.jpg"):
            result = broker.dispatch(ActionRequest("set_wallpaper", {"path": path}))
            self.assertFalse(result.ok, path)

    def test_refuses_non_image_files(self):
        result = self.broker(execute=True, applier=FakeApplier()).dispatch(
            ActionRequest("set_wallpaper", {"path": "notes.txt"})
        )
        self.assertFalse(result.ok)
        self.assertIn("Format refusé", result.message)

    def test_service_requires_confirmation_before_changing_desktop(self):
        applier = FakeApplier()
        service = SystemService(broker=self.broker(execute=True, applier=applier))
        request = ActionRequest("set_wallpaper", {"path": "lac.png"})

        refused = service.dispatch(request, confirm=lambda _: False)
        self.assertEqual(refused.data["status"], "annulee")
        self.assertEqual(applier.calls, [])

        no_terminal = service.dispatch(request)
        self.assertEqual(no_terminal.data["status"], "confirmation_requise")
        self.assertEqual(applier.calls, [])

        accepted = service.dispatch(request, confirm=lambda _: True)
        self.assertTrue(accepted.ok)
        self.assertEqual(applier.calls, [(self.root / "lac.png").resolve()])

    def test_no_confirmation_prompt_for_an_action_that_would_be_refused(self):
        asked = []
        service = SystemService(broker=self.broker(execute=True, applier=FakeApplier()))
        result = service.dispatch(
            ActionRequest("set_wallpaper", {"path": "notes.txt"}),
            confirm=lambda request: asked.append(request) or True,
        )
        self.assertFalse(result.ok)
        self.assertEqual(asked, [])
        self.assertEqual(result.data["status"], "refusee")

    def test_rules_understand_wallpaper_requests_offline(self):
        self.assertEqual(
            RuleBasedPlanner().plan("Change mon fond d'écran pour lac.png"),
            ActionRequest("set_wallpaper", {"path": "lac.png"}),
        )

    def test_journal_keeps_only_the_image_path(self):
        service = SystemService(broker=self.broker(applier=FakeApplier()))
        service.dispatch(ActionRequest("set_wallpaper", {"path": "lac.png", "extra": "x"}))
        event = service.recent_actions(1)[0]
        self.assertEqual(event["arguments"], {"path": "lac.png"})


class TerminalThemeTests(unittest.TestCase):
    def test_terminal_switches_colours_after_theme_change(self):
        broker = ActionBroker()
        answers = iter(["Mets le thème vert", "/quitter"])
        outputs = []
        terminal = TerminalIA(
            Agent(RuleBasedPlanner(), service=SystemService(broker=broker)),
            input_fn=lambda _: next(answers),
            output_fn=outputs.append,
            palette=Palette(True),
        )
        terminal.run()
        self.assertEqual(terminal.palette.theme, "vert")
        self.assertIn("38;2;57;255;20", terminal.palette.accent("x"))

    def test_confirmation_describes_wallpaper_change(self):
        text = TerminalIA.describe(ActionRequest("set_wallpaper", {"path": "lac.png"}))
        self.assertIn("fond d'écran", text)


class CliIsolationTests(unittest.TestCase):
    def test_config_dir_can_be_redirected(self):
        with tempfile.TemporaryDirectory() as folder:
            old = os.environ.get("IOS_IA_CONFIG_DIR")
            os.environ["IOS_IA_CONFIG_DIR"] = folder
            try:
                AppearanceStore().set_theme("rouge")
                self.assertTrue((Path(folder) / "apparence.json").exists())
            finally:
                if old is None:
                    os.environ.pop("IOS_IA_CONFIG_DIR")
                else:
                    os.environ["IOS_IA_CONFIG_DIR"] = old


if __name__ == "__main__":
    unittest.main()


class BuiltinWallpaperTests(unittest.TestCase):
    def test_lexos_wallpapers_are_shipped(self):
        from ios_ia.apparence import BUILTIN_WALLPAPERS, builtin_wallpaper

        for name in BUILTIN_WALLPAPERS:
            self.assertTrue(builtin_wallpaper(name).is_file(), name)
        self.assertEqual(builtin_wallpaper("Nomade").name, "lexos-nomade.jpg")
        self.assertIsNone(builtin_wallpaper("../../etc/passwd"))

    def test_builtin_wallpaper_needs_confirmation_then_applies(self):
        applier = FakeApplier()
        service = SystemService(broker=ActionBroker(execute=True, wallpaper_applier=applier))
        request = ActionRequest("set_wallpaper", {"name": "lexos-nomade"})
        self.assertEqual(service.dispatch(request).data["status"], "confirmation_requise")
        self.assertEqual(applier.calls, [])
        self.assertTrue(service.dispatch(request, confirm=lambda _: True).ok)
        self.assertEqual(applier.calls[0].name, "lexos-nomade.jpg")
        self.assertEqual(service.recent_actions(1)[0]["arguments"], {"name": "lexos-nomade"})

    def test_unknown_builtin_is_refused_without_asking(self):
        asked = []
        service = SystemService(broker=ActionBroker(execute=True, wallpaper_applier=FakeApplier()))
        result = service.dispatch(
            ActionRequest("set_wallpaper", {"name": "../secret"}),
            confirm=lambda r: asked.append(r) or True,
        )
        self.assertFalse(result.ok)
        self.assertEqual(asked, [])

    def test_rules_understand_builtin_wallpapers_offline(self):
        planner = RuleBasedPlanner()
        self.assertEqual(
            planner.plan("Mets le fond d'écran LexOS nomade"),
            ActionRequest("set_wallpaper", {"name": "lexos-nomade"}),
        )
        self.assertEqual(
            planner.plan("change le fond pour lexos"),
            ActionRequest("set_wallpaper", {"name": "lexos"}),
        )


class PersonalWallpaperTests(unittest.TestCase):
    def test_add_then_apply_personal_image(self):
        with tempfile.TemporaryDirectory() as folder:
            old = os.environ.get("IOS_IA_CONFIG_DIR")
            os.environ["IOS_IA_CONFIG_DIR"] = folder
            try:
                from ios_ia.apparence import add_personal_wallpaper, list_personal_wallpapers

                source = Path(folder) / "Mon chalet été.PNG"
                source.write_bytes(b"\x89PNG")
                added = add_personal_wallpaper(source)
                self.assertTrue(source.exists())  # copiée, jamais déplacée
                self.assertEqual(list_personal_wallpapers(), [added])
                again = add_personal_wallpaper(source)
                self.assertNotEqual(added, again)  # aucun écrasement

                applier = FakeApplier()
                service = SystemService(broker=ActionBroker(execute=True, wallpaper_applier=applier))
                result = service.dispatch(ActionRequest("set_wallpaper", {"perso": added.name}), confirm=lambda r: True)
                self.assertTrue(result.ok, result.message)
                self.assertEqual(applier.calls, [added.resolve()])
                self.assertEqual(service.recent_actions(1)[0]["arguments"], {"perso": added.name})

                for bad in ("../apparence.json", "/etc/passwd", "sous/dossier.png"):
                    refused = service.dispatch(ActionRequest("set_wallpaper", {"perso": bad}), confirm=lambda r: True)
                    self.assertFalse(refused.ok, bad)
            finally:
                if old is None:
                    os.environ.pop("IOS_IA_CONFIG_DIR")
                else:
                    os.environ["IOS_IA_CONFIG_DIR"] = old

    def test_only_images_can_be_added(self):
        from ios_ia.apparence import add_personal_wallpaper

        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "virus.exe"
            script.write_bytes(b"MZ")
            with self.assertRaises(ValueError):
                add_personal_wallpaper(script, Path(folder) / "fonds")
