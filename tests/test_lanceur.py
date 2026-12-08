import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ios_ia import lanceur


def write_desktop(folder: Path, ident: str, **fields):
    lines = ["[Desktop Entry]", "Type=Application"] + [f"{k}={v}" for k, v in fields.items()]
    (folder / f"{ident}.desktop").write_text("\n".join(lines) + "\n", encoding="utf-8")


@unittest.skipIf(os.name == "nt", "le dock lit les fichiers .desktop de Linux")
class LanceurTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        apps = base / "share" / "applications"
        apps.mkdir(parents=True)
        write_desktop(apps, "xfce4-terminal", Name="Terminal", Exec="xfce4-terminal %U", Icon="xfce4-terminal")
        write_desktop(apps, "thunar", **{"Name": "File Manager", "Name[fr]": "Fichiers", "Exec": "thunar %F"})
        write_desktop(apps, "cache", Name="Caché", Exec="cache", NoDisplay="true")
        write_desktop(apps, "firefox-esr", Name="Firefox", Exec="firefox-esr %u")
        self.env = mock.patch.dict(os.environ, {"XDG_DATA_DIRS": str(base / "share"),
                                                "XDG_DATA_HOME": str(base / "home")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_lists_visible_apps_with_french_names(self):
        names = [app.name for app in lanceur.list_apps()]
        self.assertEqual(names, ["Fichiers", "Firefox", "Terminal"])

    def test_default_pins_pick_existing_apps(self):
        self.assertEqual(lanceur.default_pins(), ["xfce4-terminal", "thunar", "firefox-esr"])

    def test_exec_codes_are_removed(self):
        self.assertEqual(lanceur._exec_argv("firefox-esr %u"), ["firefox-esr"])
        self.assertEqual(lanceur._exec_argv('sh -c "echo salut" %F'), ["sh", "-c", "echo salut"])

    def test_launch_runs_exec_line_first(self):
        app = lanceur.find_app("thunar")
        calls = []
        with mock.patch.object(lanceur.shutil, "which", lambda name: f"/usr/bin/{name}"), \
             mock.patch.object(lanceur, "_start", lambda argv: calls.append(argv)), \
             mock.patch.object(lanceur, "_failed", lambda p, w=1.5: None):
            self.assertIsNone(lanceur.launch(app))
        self.assertEqual(calls, [["thunar"]])

    def test_launch_falls_back_then_reports_error(self):
        app = lanceur.find_app("thunar")
        calls = []
        with mock.patch.object(lanceur.shutil, "which", lambda name: f"/usr/bin/{name}"), \
             mock.patch.object(lanceur, "_start", lambda argv: calls.append(argv)), \
             mock.patch.object(lanceur, "_failed", lambda p, w=1.5: "cannot open display"):
            error = lanceur.launch(app)
        self.assertEqual(calls, [["thunar"], ["/usr/bin/gtk-launch", "thunar"]])
        self.assertIn("cannot open display", error)


if __name__ == "__main__":
    unittest.main()


class IconPathTests(unittest.TestCase):
    def test_finds_largest_png_in_any_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for folder in ("icons/hicolor/48x48/apps", "icons/hicolor/256x256/apps", "icons/Humanity/apps/64"):
                (base / folder).mkdir(parents=True)
            (base / "icons/hicolor/48x48/apps/monapp.png").write_bytes(b"p")
            (base / "icons/hicolor/256x256/apps/monapp.png").write_bytes(b"p")
            (base / "icons/Humanity/apps/64/autre.png").write_bytes(b"p")
            with mock.patch.dict(os.environ, {"XDG_DATA_DIRS": str(base), "XDG_DATA_HOME": str(base / "h")}), \
                 mock.patch.object(lanceur, "current_icon_theme", lambda: None):
                lanceur.icon_path.cache_clear()
                self.assertIn("256x256", str(lanceur.icon_path("monapp")))
                self.assertTrue(str(lanceur.icon_path("autre")).endswith("apps/64/autre.png"))
                self.assertIsNone(lanceur.icon_path("absente"))
                lanceur.icon_path.cache_clear()
