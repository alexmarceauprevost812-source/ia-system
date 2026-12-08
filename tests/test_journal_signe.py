import json
import tempfile
import unittest
from pathlib import Path

from ios_ia.journal import ActionJournal, build_event


def event(action="list_files"):
    return build_event(action, {"path": "."}, "autorisee", "reussie", True, "claude")


class SignedJournalTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "actions.jsonl"

    def tearDown(self):
        self.folder.cleanup()

    def test_untouched_journal_is_verified(self):
        journal = ActionJournal(self.path)
        for _ in range(3):
            journal.append(event())
        intact, why = journal.verify()
        self.assertTrue(intact, why)
        self.assertIn("3 action", why)

    def test_modified_line_is_detected(self):
        journal = ActionJournal(self.path)
        for _ in range(3):
            journal.append(event())
        lines = self.path.read_text(encoding="utf-8").splitlines()
        tampered = json.loads(lines[1])
        tampered["status"] = "refusee"
        lines[1] = json.dumps(tampered, ensure_ascii=False)
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        intact, why = ActionJournal(self.path).verify()
        self.assertFalse(intact)
        self.assertIn("Ligne 2", why)

    def test_deleted_line_is_detected(self):
        journal = ActionJournal(self.path)
        for _ in range(3):
            journal.append(event())
        lines = self.path.read_text(encoding="utf-8").splitlines()
        del lines[1]
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        intact, _ = ActionJournal(self.path).verify()
        self.assertFalse(intact)

    def test_chain_continues_after_restart(self):
        ActionJournal(self.path).append(event())
        ActionJournal(self.path).append(event())
        self.assertTrue(ActionJournal(self.path).verify()[0])

    def test_journal_rotates_when_too_big(self):
        journal = ActionJournal(self.path, max_bytes=600)
        for _ in range(10):
            journal.append(event())
        self.assertTrue(journal.archive_path.exists())
        self.assertLess(self.path.stat().st_size, 1200)
        self.assertTrue(journal.verify()[0])
        self.assertTrue(journal.recent(1))

    def test_old_unsigned_lines_are_tolerated(self):
        self.path.write_text(json.dumps(event()) + "\n", encoding="utf-8")
        journal = ActionJournal(self.path)
        journal.append(event())
        self.assertTrue(journal.verify()[0])


if __name__ == "__main__":
    unittest.main()


class RefusalFlagTests(unittest.TestCase):
    def test_status_comes_from_flag_not_message_text(self):
        from ios_ia.actions import ActionBroker
        from ios_ia.models import ActionRequest
        from ios_ia.service import SystemService

        service = SystemService(broker=ActionBroker())
        result = service.dispatch(ActionRequest("list_files", {"path": ".."}))
        self.assertTrue(result.data["refused"])
        self.assertEqual(result.data["status"], "refusee")

    def test_ollama_timeout_is_generous_and_adjustable(self):
        import os
        from unittest import mock

        from ios_ia.planners import OllamaPlanner

        self.assertGreaterEqual(OllamaPlanner().timeout, 120)
        with mock.patch.dict(os.environ, {"IOS_IA_OLLAMA_TIMEOUT": "300"}):
            self.assertEqual(OllamaPlanner().timeout, 300)
