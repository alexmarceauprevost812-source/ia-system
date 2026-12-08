import contextlib
import io
import unittest
from unittest import mock

from ios_ia.cli import main


class CliTests(unittest.TestCase):
    def test_no_request_prints_help(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = main([])
        self.assertEqual(exit_code, 0)
        self.assertIn("Agent système", output.getvalue())

    def test_rules_provider_runs_without_ollama(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = main(["--provider", "regles", "Affiche les paramètres"])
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
                    "--ollama-url",
                    "http://127.0.0.1:9",
                    "Affiche les paramètres",
                ]
            )
        self.assertEqual(exit_code, 0)
        self.assertIn("IA : hybride", output.getvalue())


if __name__ == "__main__":
    unittest.main()
