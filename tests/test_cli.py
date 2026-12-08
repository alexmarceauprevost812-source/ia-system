import contextlib
import io
import unittest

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


if __name__ == "__main__":
    unittest.main()
