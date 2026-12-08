import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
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
                code = main([
                    "--root", directory,
                    "--journal", ":memory:",
                    "--permissions", str(Path(directory) / "permissions.json"),
                ])
        self.assertEqual(code, 0)
        result = json.loads(stdout.getvalue())
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["provider"], "service")
        self.assertEqual(result["data"]["status"], "reussie")

    def test_service_rejects_invalid_json(self):
        with tempfile.TemporaryDirectory() as directory:
            stdin = io.StringIO("pas du json\n")
            stdout = io.StringIO()
            with (
                patch("sys.stdin", stdin),
                contextlib.redirect_stdout(stdout),
            ):
                code = main([
                    "--journal", ":memory:",
                    "--permissions", str(Path(directory) / "permissions.json"),
                ])
        self.assertEqual(code, 0)
        self.assertFalse(json.loads(stdout.getvalue())["ok"])

    @patch("ios_ia.actions.subprocess.Popen")
    def test_incoming_confirmed_flag_is_ignored(self, popen):
        with tempfile.TemporaryDirectory() as directory:
            request = {
                "id": 9,
                "action": "open_application",
                "arguments": {"name": "firefox"},
                "confirmed": True,
            }
            stdin = io.StringIO(json.dumps(request) + "\n")
            stdout = io.StringIO()
            with (
                patch("sys.stdin", stdin),
                contextlib.redirect_stdout(stdout),
            ):
                code = main([
                    "--root", directory,
                    "--execute",
                    "--journal", ":memory:",
                    "--permissions", str(Path(directory) / "permissions.json"),
                ])
        self.assertEqual(code, 0)
        result = json.loads(stdout.getvalue())["result"]
        self.assertTrue(result["data"]["confirmation_required"])
        popen.assert_not_called()

    def test_service_initiates_confirmation_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            permissions = Path(directory) / "permissions.json"
            permissions.write_text('{"set_theme":"confirm"}', encoding="utf-8")
            messages = [
                {
                    "id": 7,
                    "operation": "dispatch",
                    "action": "set_theme",
                    "arguments": {"theme": "vert"},
                    "can_confirm": True,
                },
                {"id": 7, "type": "confirmation", "confirmed": True},
            ]
            stdin = io.StringIO("".join(json.dumps(item) + "\n" for item in messages))
            stdout = io.StringIO()
            with (
                patch("sys.stdin", stdin),
                contextlib.redirect_stdout(stdout),
                patch.dict(os.environ, {"IOS_IA_CONFIG_DIR": directory}),
            ):
                code = main([
                    "--journal", ":memory:",
                    "--permissions", str(permissions),
                ])
            lines = [json.loads(line) for line in stdout.getvalue().splitlines()]
        self.assertEqual(code, 0)
        self.assertEqual(lines[0]["type"], "confirmation_required")
        self.assertEqual(lines[0]["action"], "set_theme")
        self.assertEqual(lines[1]["type"], "result")
        self.assertTrue(lines[1]["result"]["ok"])


if __name__ == "__main__":
    unittest.main()
