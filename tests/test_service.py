import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ios_ia.actions import ActionBroker
from ios_ia.journal import ActionJournal, MemoryJournal
from ios_ia.models import ActionRequest
from ios_ia.permissions import Permission, PermissionPolicy
from ios_ia.service import SystemService


class SystemServiceTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.journal = MemoryJournal()
        self.service = SystemService(
            broker=ActionBroker(root=self.root), journal=self.journal
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_unknown_action_is_denied_and_logged(self):
        result = self.service.dispatch(
            ActionRequest("shell", {"command": "secret"}), brain="test"
        )
        self.assertFalse(result.ok)
        event = self.journal.recent(1)[0]
        self.assertEqual(event["status"], "refusee")
        self.assertEqual(event["arguments"], {})
        self.assertEqual(event["brain"], "test")

    @patch("ios_ia.actions.subprocess.Popen")
    def test_real_mode_requires_confirmation(self, popen):
        service = SystemService(
            broker=ActionBroker(root=self.root, execute=True),
            journal=MemoryJournal(),
        )
        result = service.dispatch(ActionRequest("open_application", {"name": "firefox"}))
        self.assertFalse(result.ok)
        self.assertTrue(result.data["confirmation_required"])
        popen.assert_not_called()

    @patch("ios_ia.actions.subprocess.Popen")
    def test_cancelled_action_is_logged_without_execution(self, popen):
        journal = MemoryJournal()
        service = SystemService(
            broker=ActionBroker(root=self.root, execute=True), journal=journal
        )
        result = service.dispatch(
            ActionRequest("open_application", {"name": "firefox"}),
            confirm=lambda request: False,
        )
        self.assertTrue(result.data["cancelled"])
        self.assertEqual(journal.recent(1)[0]["status"], "annulee")
        popen.assert_not_called()

    @patch("ios_ia.actions.shutil.which", return_value="/usr/bin/firefox")
    @patch("ios_ia.actions.subprocess.Popen")
    def test_confirmed_action_can_execute(self, popen, which):
        popen.return_value.pid = 123
        service = SystemService(
            broker=ActionBroker(root=self.root, execute=True),
            journal=MemoryJournal(),
        )
        result = service.dispatch(
            ActionRequest("open_application", {"name": "firefox"}),
            confirm=lambda request: True,
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.data["pid"], 123)
        self.assertEqual(result.data["status"], "reussie")
        popen.assert_called_once()

    @patch("ios_ia.actions.subprocess.Popen")
    def test_simulation_is_logged(self, popen):
        result = self.service.dispatch(
            ActionRequest("open_application", {"name": "firefox"})
        )
        self.assertTrue(result.data["simulated"])
        self.assertEqual(self.journal.recent(1)[0]["status"], "simulee")
        popen.assert_not_called()

    def test_conversation_content_is_never_logged(self):
        secret = "Ceci est une conversation privée"
        self.service.dispatch(ActionRequest("respond", {"message": secret}))
        self.assertEqual(self.journal.recent(), [])

    def test_policy_can_explicitly_deny_an_action(self):
        service = SystemService(
            broker=ActionBroker(root=self.root),
            policy=PermissionPolicy({"list_files": Permission.DENY}),
            journal=MemoryJournal(),
        )
        result = service.dispatch(ActionRequest("list_files", {"path": "."}))
        self.assertFalse(result.ok)
        self.assertEqual(result.data["decision"], "refusee")

    def test_file_journal_persists_safe_events(self):
        path = self.root / "actions.jsonl"
        journal = ActionJournal(path)
        service = SystemService(broker=ActionBroker(root=self.root), journal=journal)
        service.dispatch(ActionRequest("show_settings"), brain="regles")
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        event = json.loads(lines[0])
        self.assertEqual(event["action"], "show_settings")
        self.assertEqual(event["arguments"], {})
        self.assertEqual(journal.recent(1)[0]["id"], event["id"])

    def test_memory_journal_has_a_size_limit(self):
        journal = MemoryJournal(max_events=2)
        for index in range(3):
            journal.append({"index": index})
        self.assertEqual(journal.recent(10), [{"index": 1}, {"index": 2}])


if __name__ == "__main__":
    unittest.main()
