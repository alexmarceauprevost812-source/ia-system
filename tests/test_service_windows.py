import os
import sys
import unittest
from unittest import mock

from ios_ia.models import ActionRequest
from ios_ia.service_client import ServiceClient


class WindowsServiceTests(unittest.TestCase):
    def test_accents_survive_a_windows_style_pipe_encoding(self):
        # Sous Windows, les tubes sont en cp1252 par défaut.
        with mock.patch.dict(os.environ, {"PYTHONIOENCODING": "cp1252"}):
            with ServiceClient(journal=":memory:") as client:
                result = client.dispatch(ActionRequest("set_theme", {"theme": "doré"}))
        self.assertIn("Thème inconnu", result.message)
        self.assertIn("doré", result.message)

    def test_frozen_exe_relaunches_itself_in_service_mode(self):
        captured = {}

        class FakeProcess:
            def __init__(self, command, **kwargs):
                captured["command"] = command
                captured["env"] = kwargs["env"]
                raise OSError("arrêt du test")

        with mock.patch.object(sys, "frozen", True, create=True), mock.patch(
            "subprocess.Popen", FakeProcess
        ):
            with self.assertRaises(Exception):
                ServiceClient(journal=":memory:")
        self.assertEqual(captured["command"][:2], [sys.executable, "--ios-ia-service"])
        self.assertEqual(captured["env"]["PYTHONIOENCODING"], "utf-8")

    def test_embedded_flag_runs_the_service(self):
        from ios_ia import service_cli

        with mock.patch.object(sys, "argv", ["ios-ia.exe", "--ios-ia-service", "--journal", ":memory:"]), \
             mock.patch.object(service_cli, "main", return_value=0) as fake_main:
            with self.assertRaises(SystemExit):
                service_cli.run_embedded_service_if_requested()
        fake_main.assert_called_once_with(["--journal", ":memory:"])

    def test_no_flag_means_normal_program(self):
        from ios_ia import service_cli

        with mock.patch.object(sys, "argv", ["ios-ia.exe", "--provider", "hybride"]):
            service_cli.run_embedded_service_if_requested()  # ne quitte pas


if __name__ == "__main__":
    unittest.main()
