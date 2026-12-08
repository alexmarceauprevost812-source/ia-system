import contextlib
import io
import json
import tempfile
import unittest
from unittest.mock import patch

from ios_ia.service_cli import main


class ServiceCliTests(unittest.TestCase):
    def test_service_accepts_json_lines_without_ai(self):
        with tempfile.TemporaryDirectory() as directory:
            stdin = io.StringIO('{"action":"show_settings","arguments":{}}\n')
            stdout = io.StringIO()
            with (
                patch("sys.stdin", stdin),
                contextlib.redirect_stdout(stdout),
            ):
                code = main(["--root", directory, "--journal", ":memory:"])
        self.assertEqual(code, 0)
        result = json.loads(stdout.getvalue())
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["provider"], "service")
        self.assertEqual(result["data"]["status"], "reussie")

    def test_service_rejects_invalid_json(self):
        stdin = io.StringIO("pas du json\n")
        stdout = io.StringIO()
        with (
            patch("sys.stdin", stdin),
            contextlib.redirect_stdout(stdout),
        ):
            code = main(["--journal", ":memory:"])
        self.assertEqual(code, 0)
        self.assertFalse(json.loads(stdout.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main()
