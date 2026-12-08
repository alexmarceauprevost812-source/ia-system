import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from ios_ia.actions import ActionBroker
from ios_ia.models import ActionRequest
from ios_ia.permissions import PermissionPolicy
from ios_ia.planners import RuleBasedPlanner
from ios_ia.pouvoirs import diagnose, format_status, plan_downloads
from ios_ia.service import SystemService
from ios_ia.terminal import TerminalIA


def fake_status(**changes):
    status = {
        "cpu_percent": 12.0, "memory_percent": 40.0, "memory_used_gb": 6.4,
        "memory_total_gb": 16.0, "disk": "C:\\", "disk_free_gb": 60.7,
        "disk_total_gb": 476.0,
        "top_memory": [{"name": "chrome", "memory_gb": 2.1, "cpu": 3.0},
                       {"name": "ollama", "memory_gb": 5.2, "cpu": 1.0}],
        "top_cpu": [{"name": "chrome", "memory_gb": 2.1, "cpu": 3.0}],
        "gpu": {"name": "NVIDIA GeForce RTX 5060", "percent": 5.0,
                "memory_used_gb": 1.0, "memory_total_gb": 8.0},
    }
    status.update(changes)
    return status


class DiagnosticTests(unittest.TestCase):
    def test_nothing_wrong(self):
        self.assertIn("Rien d'anormal", diagnose(fake_status())[0])

    def test_full_memory_names_the_culprit(self):
        findings = diagnose(fake_status(memory_percent=93.0))
        self.assertIn("mémoire est presque pleine", findings[0])
        self.assertIn("chrome", findings[0])

    def test_busy_cpu_and_full_disk(self):
        text = " ".join(diagnose(fake_status(cpu_percent=97.0, disk_free_gb=8.0)))
        self.assertIn("processeur roule à fond", text)
        self.assertIn("disque est presque plein", text)

    def test_gpu_full_with_ollama(self):
        gpu = {"name": "RTX 5060", "percent": 3.0, "memory_used_gb": 7.6, "memory_total_gb": 8.0}
        text = " ".join(diagnose(fake_status(gpu=gpu)))
        self.assertIn("carte graphique", text)
        self.assertIn("Ollama", text)

    def test_report_in_quebec_french_format(self):
        text = format_status(fake_status())
        self.assertIn("60,7 Go libres", text)
        self.assertIn("RTX 5060", text)

    def test_status_is_allowed_without_confirmation(self):
        service = SystemService(broker=ActionBroker(status_collector=fake_status))
        result = service.dispatch(ActionRequest("system_status"))
        self.assertTrue(result.ok)
        self.assertIn("Diagnostic", result.message)

    def test_rules_understand_slow_computer(self):
        for phrase in ("Pourquoi mon ordi est lent ?", "mon pc rame", "c'est quoi l'état de mon ordi"):
            self.assertEqual(RuleBasedPlanner().plan(phrase).name, "system_status", phrase)


class DownloadsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.downloads = base / "Downloads"
        self.downloads.mkdir()
        self.receipts = base / "recus"
        old = time.time() - 3600
        for name in ("photo.JPG", "facture.pdf", "chanson.mp3", "jeu.zip",
                     "setup.exe", "notes.txt", "bizarre.xyz", ".cache.png",
                     "film.mp4.crdownload", "desktop.ini"):
            path = self.downloads / name
            path.write_bytes(b"x")
            os.utime(path, (old, old))
        (self.downloads / "frais.png").write_bytes(b"x")  # modifié à l'instant
        (self.downloads / "Projets").mkdir()
        self.service = SystemService(broker=self.broker(execute=True))

    def tearDown(self):
        self.tmp.cleanup()

    def broker(self, execute):
        return ActionBroker(execute=execute, downloads_dir=self.downloads, receipts_dir=self.receipts)

    def test_plan_only_touches_safe_known_files(self):
        moved = {source.name for source, _ in plan_downloads(self.downloads)}
        self.assertEqual(
            moved, {"photo.JPG", "facture.pdf", "chanson.mp3", "jeu.zip", "setup.exe", "notes.txt"}
        )

    def test_simulation_moves_nothing(self):
        service = SystemService(broker=self.broker(execute=False))
        result = service.dispatch(ActionRequest("organize_downloads"))
        self.assertTrue(result.data["simulated"])
        self.assertTrue((self.downloads / "photo.JPG").exists())

    def test_confirmation_shows_the_plan_and_refusal_moves_nothing(self):
        shown = []
        result = self.service.dispatch(
            ActionRequest("organize_downloads"), confirm=lambda r: shown.append(r) or False
        )
        self.assertEqual(result.data["status"], "annulee")
        self.assertIn("6 fichier(s) à ranger", shown[0].arguments["_apercu"])
        self.assertIn("ranger ton dossier Téléchargements", TerminalIA.describe(shown[0]))
        self.assertTrue((self.downloads / "facture.pdf").exists())

    def test_organize_then_undo_restores_everything(self):
        before = sorted(p.name for p in self.downloads.iterdir())
        done = self.service.dispatch(ActionRequest("organize_downloads"), confirm=lambda r: True)
        self.assertTrue(done.ok, done.message)
        self.assertTrue((self.downloads / "Images" / "photo.JPG").exists())
        self.assertTrue((self.downloads / "Documents" / "facture.pdf").exists())
        self.assertTrue((self.downloads / "bizarre.xyz").exists())
        undone = self.service.dispatch(ActionRequest("undo_organize"), confirm=lambda r: True)
        self.assertTrue(undone.ok, undone.message)
        self.assertEqual(sorted(p.name for p in self.downloads.iterdir()), before)

    def test_never_overwrites_an_existing_file(self):
        (self.downloads / "Documents").mkdir()
        (self.downloads / "Documents" / "facture.pdf").write_text("ancienne", encoding="utf-8")
        self.service.dispatch(ActionRequest("organize_downloads"), confirm=lambda r: True)
        self.assertEqual((self.downloads / "Documents" / "facture.pdf").read_text(encoding="utf-8"), "ancienne")
        self.assertTrue((self.downloads / "Documents" / "facture (2).pdf").exists())

    def test_nothing_to_do_does_not_ask(self):
        empty = Path(self.tmp.name) / "Vide"
        empty.mkdir()
        asked = []
        service = SystemService(broker=ActionBroker(execute=True, downloads_dir=empty, receipts_dir=self.receipts))
        result = service.dispatch(ActionRequest("organize_downloads"), confirm=lambda r: asked.append(r) or True)
        self.assertIn("Rien à ranger", result.message)
        self.assertEqual(asked, [])

    def test_tampered_receipt_outside_downloads_is_refused(self):
        self.receipts.mkdir()
        (self.receipts / "rangement-20990101-000000-000000.json").write_text(
            json.dumps([{"de": "/etc/passwd", "vers": str(self.downloads / "x")}]), encoding="utf-8"
        )
        result = self.service.dispatch(ActionRequest("undo_organize"), confirm=lambda r: True)
        self.assertFalse(result.ok)
        self.assertTrue(result.data.get("refused"))

    def test_rules_understand_organize_and_undo(self):
        planner = RuleBasedPlanner()
        self.assertEqual(planner.plan("Range mes téléchargements").name, "organize_downloads")
        self.assertEqual(planner.plan("fais du ménage dans mes téléchargements").name, "organize_downloads")
        self.assertEqual(planner.plan("Annule le rangement").name, "undo_organize")


class PermissionsUpdateTests(unittest.TestCase):
    def test_old_file_refuses_new_actions_until_user_updates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "permissions.json"
            path.write_text(json.dumps({"respond": "allow", "set_theme": "deny"}), encoding="utf-8")
            service = SystemService(
                broker=ActionBroker(status_collector=fake_status),
                policy=PermissionPolicy.from_file(path),
            )
            refused = service.dispatch(ActionRequest("system_status"))
            self.assertFalse(refused.ok)
            self.assertIn("--maj-permissions", refused.message)

            added = PermissionPolicy.add_missing_defaults(path)
            self.assertIn("system_status", added)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["set_theme"], "deny")  # réglage de l'utilisateur conservé
            self.assertEqual(data["organize_downloads"], "confirm")
            self.assertEqual(PermissionPolicy.add_missing_defaults(path), [])


if __name__ == "__main__":
    unittest.main()


class PersonalFolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        for folder in ("Downloads", "Documents", "Pictures"):
            (self.home / folder).mkdir()
        (self.home / "Documents" / "Factures").mkdir()
        (self.home / "Documents" / "Factures" / "Facture-Hydro-Québec-oct.pdf").write_bytes(b"x")
        (self.home / "Documents" / "recette pâté chinois.docx").write_bytes(b"x")
        (self.home / "Documents" / ".secret-facture.pdf").write_bytes(b"x")
        big = self.home / "Downloads" / "lexos-pro.iso"
        with big.open("wb") as stream:
            stream.truncate(60 * 1024**2)
        self.opened = []
        self.broker = ActionBroker(
            execute=True, home=self.home,
            folder_opener=lambda path: self.opened.append(path) or None,
        )
        self.service = SystemService(broker=self.broker)

    def tearDown(self):
        self.tmp.cleanup()

    def test_find_by_name_ignoring_accents_and_hidden_files(self):
        result = self.service.dispatch(ActionRequest("find_files", {"query": "facture hydro quebec"}))
        self.assertIn("Facture-Hydro-Québec-oct.pdf", result.message)
        self.assertNotIn(".secret", result.message)
        self.assertEqual(self.service.recent_actions(1)[0]["arguments"], {})  # recherche non journalisée

    def test_find_nothing(self):
        result = self.service.dispatch(ActionRequest("find_files", {"query": "pizza"}))
        self.assertIn("Aucun fichier trouvé", result.message)

    def test_biggest_files(self):
        result = self.service.dispatch(ActionRequest("biggest_files"))
        self.assertIn("lexos-pro.iso", result.message)
        self.assertIn("60 Mo", result.message)

    def test_open_known_folder_needs_confirmation(self):
        self.assertEqual(
            self.service.dispatch(ActionRequest("open_folder", {"name": "téléchargements"})).data["status"],
            "confirmation_requise",
        )
        self.assertEqual(self.opened, [])
        result = self.service.dispatch(ActionRequest("open_folder", {"name": "Téléchargements"}), confirm=lambda r: True)
        self.assertTrue(result.ok)
        self.assertEqual(self.opened, [self.home / "Downloads"])

    def test_open_folder_refuses_any_other_path(self):
        for name in ("/etc", "C:\\Windows", "..", "System32", "../Documents"):
            result = self.service.dispatch(ActionRequest("open_folder", {"name": name}), confirm=lambda r: True)
            self.assertFalse(result.ok, name)
        self.assertEqual(self.opened, [])

    def test_rules(self):
        planner = RuleBasedPlanner()
        self.assertEqual(planner.plan("Ouvre mes téléchargements"), ActionRequest("open_folder", {"name": "telechargements"}))
        self.assertEqual(planner.plan("Ouvre Firefox").name, "open_application")
        self.assertEqual(planner.plan("Qu'est-ce qui prend de la place ?").name, "biggest_files")
        found = planner.plan("Trouve ma facture Hydro")
        self.assertEqual(found.name, "find_files")
        self.assertIn("facture hydro", found.arguments["query"])

    def test_uptime_advice(self):
        text = " ".join(diagnose(fake_status(uptime_days=9.0)))
        self.assertIn("9 jours", text)


class LexosCommandTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.broker = ActionBroker(execute=True, system="linux",
                                   lexos_runner=lambda argv: self.calls.append(argv) or None,
                                   brightness_checker=lambda level: True, in_wsl=False)
        self.service = SystemService(broker=self.broker)

    def test_brightness_in_safe_range(self):
        result = self.service.dispatch(ActionRequest("lexos_luminosite", {"niveau": 60}))
        self.assertTrue(result.ok)
        self.assertEqual(self.calls, [["lexos-brightness", "60"]])

    def test_brightness_never_black_screen_or_weird_values(self):
        for value in (0, 5, 101, -10, "60; rm -rf ~", True, 50.5):
            result = self.service.dispatch(ActionRequest("lexos_luminosite", {"niveau": value}))
            self.assertFalse(result.ok, value)
        self.assertEqual(self.calls, [])

    def test_capture(self):
        self.assertTrue(self.service.dispatch(ActionRequest("lexos_capture")).ok)
        self.assertEqual(self.calls, [["lexos-capture"]])

    def test_simulated_without_execute(self):
        service = SystemService(broker=ActionBroker(execute=False, lexos_runner=lambda a: self.calls.append(a)))
        self.assertTrue(service.dispatch(ActionRequest("lexos_capture")).data["simulated"])
        self.assertEqual(self.calls, [])

    def test_runner_refuses_anything_off_the_list(self):
        from ios_ia.pouvoirs import run_lexos_command

        self.assertEqual(run_lexos_command(["rm", "-rf", "/"]), "Commande LexOS refusée.")

    def test_lexos_apps_are_known_on_linux(self):
        self.assertEqual(self.broker.allowed_applications["parametres"], "lexos-settings")

    def test_rules(self):
        planner = RuleBasedPlanner()
        self.assertEqual(planner.plan("mets la luminosité à 40"), ActionRequest("lexos_luminosite", {"niveau": 40}))
        self.assertEqual(planner.plan("prends une capture d'écran").name, "lexos_capture")
        self.assertEqual(planner.plan("Ouvre les paramètres"), ActionRequest("open_application", {"name": "parametres"}))
        self.assertEqual(planner.plan("Ouvre Firefox"), ActionRequest("open_application", {"name": "firefox"}))


class LinuxFallbackTests(unittest.TestCase):
    def test_brightness_uses_xrandr_without_lexos(self):
        from unittest import mock
        from ios_ia import pouvoirs

        calls = []

        class Done:
            returncode = 0
            stdout = "HDMI-1 connected primary 1920x1080+0+0\nDP-1 disconnected\n\tBrightness: 0.50\n"
            stderr = ""

        def fake_run(argv, **kwargs):
            calls.append(argv)
            return Done()

        which = lambda name: "/usr/bin/xrandr" if name == "xrandr" else None
        with mock.patch.object(pouvoirs.shutil, "which", which), mock.patch.object(pouvoirs.subprocess, "run", fake_run):
            self.assertIsNone(pouvoirs.run_lexos_command(["lexos-brightness", "50"]))
        self.assertIn(["/usr/bin/xrandr", "--output", "HDMI-1", "--brightness", "0.50"], calls)
        self.assertFalse(any("DP-1" in call for call in calls))

    def test_brightness_is_never_announced_without_proof(self):
        calls = []
        for checked, ok, phrase in ((True, True, "réglée à 50"), (False, False, "n'a pas changé"),
                                    (None, True, "je ne peux pas vérifier")):
            broker = ActionBroker(execute=True, lexos_runner=lambda argv: calls.append(argv) or None,
                                  brightness_checker=lambda level, c=checked: c, in_wsl=False)
            result = SystemService(broker=broker).dispatch(ActionRequest("lexos_luminosite", {"niveau": 50}))
            self.assertEqual(result.ok, ok)
            self.assertIn(phrase, result.message)

    def test_portail_wsl_says_so_without_trying(self):
        calls = []
        broker = ActionBroker(execute=True, lexos_runner=lambda argv: calls.append(argv) or None, in_wsl=True)
        result = SystemService(broker=broker).dispatch(ActionRequest("lexos_luminosite", {"niveau": 50}))
        self.assertFalse(result.ok)
        self.assertIn("Portail (WSL)", result.message)
        self.assertEqual(calls, [])

    def test_verify_reads_xrandr(self):
        from unittest import mock
        from ios_ia import pouvoirs

        class Done:
            returncode = 0
            stderr = ""
            def __init__(self, out): self.stdout = out

        which = lambda name: "/usr/bin/xrandr"
        for out, expected in (("\tBrightness: 0.50\n", True), ("\tBrightness: 1.0\n", False), ("screen 0\n", None)):
            with mock.patch.object(pouvoirs.shutil, "which", which), \
                 mock.patch.object(pouvoirs.subprocess, "run", lambda argv, o=out, **k: Done(o)):
                self.assertEqual(pouvoirs.verify_brightness(50), expected, out)

    def test_capture_uses_xfce_tool_without_lexos(self):
        from unittest import mock
        from ios_ia import pouvoirs

        calls = []

        class Done:
            returncode = 0
            stdout = stderr = ""

        with tempfile.TemporaryDirectory() as home:
            which = lambda name: "/usr/bin/xfce4-screenshooter" if name == "xfce4-screenshooter" else None
            with mock.patch.object(pouvoirs.shutil, "which", which), \
                 mock.patch.object(pouvoirs.subprocess, "run", lambda argv, **k: calls.append(argv) or Done()), \
                 mock.patch.object(pouvoirs.Path, "home", lambda: Path(home)):
                self.assertIsNone(pouvoirs.run_lexos_command(["lexos-capture"]))
        self.assertEqual(calls[0][:3], ["/usr/bin/xfce4-screenshooter", "--fullscreen", "--save"])
