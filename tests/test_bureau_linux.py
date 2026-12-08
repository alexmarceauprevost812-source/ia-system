import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ios_ia import bureau


class BureauLinuxTests(unittest.TestCase):
    def test_install_and_uninstall_in_home_only(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {"XDG_DATA_HOME": f"{folder}/data", "XDG_CONFIG_HOME": f"{folder}/config"}
            with mock.patch.dict(os.environ, env):
                written = bureau.install(autostart=True)
                menu = Path(folder, "data", "applications", "ios-ia.desktop")
                auto = Path(folder, "config", "autostart", "ios-ia.desktop")
                self.assertTrue(menu.exists() and auto.exists())
                text = menu.read_text(encoding="utf-8")
                self.assertIn("Exec=", text)
                self.assertIn("-m ios_ia.gui --provider hybride", text)
                self.assertIn("Icon=ios-ia", text)
                self.assertTrue(Path(folder, "data/icons/hicolor/256x256/apps/ios-ia.png").exists())
                self.assertTrue(all(str(path).startswith(folder) for path in written))
                removed = bureau.uninstall()
                self.assertEqual(len(removed), 4)
                self.assertFalse(menu.exists() or auto.exists())

    def test_icons_are_shipped(self):
        for name in ("ios-ia.png", "ios-ia-256.png", "ios-ia.ico"):
            self.assertTrue((bureau.ICONES / name).is_file(), name)


class XfceWallpaperTests(unittest.TestCase):
    def test_sets_every_screen_and_workspace(self):
        from ios_ia import apparence

        calls = []

        def fake_run(command, **kwargs):
            calls.append(command)
            class Done:
                stdout = "/backdrop/screen0/monitor0/workspace0/last-image\n/backdrop/screen0/monitor0/workspace1/last-image\n/backdrop/screen0/monitor0/workspace0/image-style\n"
            return Done()

        with mock.patch.object(apparence.subprocess, "run", fake_run):
            error = apparence._apply_xfce("xfconf-query", Path("/tmp/fond.jpg"))
        self.assertIsNone(error)
        sets = [c for c in calls if "-s" in c]
        self.assertEqual(len(sets), 2)
        self.assertTrue(all(c[-1] == "/tmp/fond.jpg" for c in sets))


if __name__ == "__main__":
    unittest.main()
