import contextlib
import io
import unittest
from unittest.mock import patch

from ios_ia.cli import main


class CliTests(unittest.TestCase):
    @patch("ios_ia.cli.TerminalIA")
    def test_no_request_opens_interactive_terminal(self, terminal_class):
        terminal_class.return_value.run.return_value = 0
        exit_code = main([])
        self.assertEqual(exit_code, 0)
        terminal_class.return_value.run.assert_called_once_with()

    def test_rules_provider_runs_without_ollama(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = main(["--provider", "regles", "Affiche les paramètres"])
        self.assertEqual(exit_code, 0)
        self.assertIn("IA : regles", output.getvalue())


if __name__ == "__main__":
    unittest.main()
