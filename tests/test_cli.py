import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock
from unittest.mock import patch

from ios_ia.cli import main


class CliTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.environment = mock.patch.dict(
            os.environ, {"IOS_IA_CONFIG_DIR": self.folder.name}
        )
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.folder.cleanup()

    @patch("ios_ia.cli.TerminalIA")
    def test_no_request_opens_interactive_terminal(self, terminal_class):
        terminal_class.return_value.run.return_value = 0
        exit_code = main([])
        self.assertEqual(exit_code, 0)
        terminal_class.return_value.run.assert_called_once_with()

    def test_rules_provider_runs_without_ollama(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = main(
                ["--journal", ":memory:", "--provider", "regles", "Affiche les paramètres"]
            )
        self.assertEqual(exit_code, 0)
        self.assertIn("IA : regles", output.getvalue())

    def test_hybrid_provider_falls_back_to_rules_offline(self):
        output = io.StringIO()
        errors = io.StringIO()
        with (
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(errors),
            mock.patch("ios_ia.planners.shutil.which", return_value=None),
        ):
            exit_code = main(
                [
                    "--provider",
                    "hybride",
                    "--journal",
                    ":memory:",
                    "--ollama-url",
                    "http://127.0.0.1:9",
                    "Affiche les paramètres",
                ]
            )
        self.assertEqual(exit_code, 0)
        self.assertIn("IA : hybride", output.getvalue())


if __name__ == "__main__":
    unittest.main()
