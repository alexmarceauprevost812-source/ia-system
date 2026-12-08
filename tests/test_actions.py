import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ios_ia.actions import ActionBroker
from ios_ia.models import ActionRequest


class ActionBrokerTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.broker = ActionBroker(root=self.root)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_unknown_action_is_refused(self):
        result = self.broker.dispatch(ActionRequest("shell", {"command": "id"}))
        self.assertFalse(result.ok)
        self.assertIn("refusée", result.message)

    @patch("ios_ia.actions.subprocess.Popen")
    def test_application_is_simulated_by_default(self, popen):
        result = self.broker.dispatch(
            ActionRequest("open_application", {"name": "firefox"})
        )
        self.assertTrue(result.ok)
        self.assertTrue(result.data["simulated"])
        popen.assert_not_called()

    def test_unlisted_application_is_refused_in_execute_mode(self):
        broker = ActionBroker(root=self.root, execute=True)
        result = broker.dispatch(
            ActionRequest("open_application", {"name": "application-inconnue"})
        )
        self.assertFalse(result.ok)
        self.assertIn("refusée", result.message)

    def test_lists_files_in_working_directory(self):
        (self.root / "document.txt").write_text("test", encoding="utf-8")
        (self.root / "dossier").mkdir()
        result = self.broker.dispatch(ActionRequest("list_files", {"path": "."}))
        self.assertTrue(result.ok)
        self.assertEqual(result.data["total"], 2)
        self.assertIn("dossier/", result.data["entries"])
        self.assertIn("document.txt", result.data["entries"])

    def test_rejects_parent_directory_escape(self):
        result = self.broker.dispatch(
            ActionRequest("list_files", {"path": "../"})
        )
        self.assertFalse(result.ok)
        self.assertIn("refusé", result.message)

    def test_rejects_absolute_path_outside_working_directory(self):
        result = self.broker.dispatch(
            ActionRequest("list_files", {"path": str(Path(self.root).parent)})
        )
        self.assertFalse(result.ok)

    def test_response_requires_text(self):
        result = self.broker.dispatch(ActionRequest("respond", {"message": 42}))
        self.assertFalse(result.ok)

    def test_real_broker_can_be_forced_into_simulation(self):
        broker = ActionBroker(root=self.root, execute=True)
        result = broker.dispatch(
            ActionRequest("open_application", {"name": "firefox"}), execute=False
        )
        self.assertTrue(result.data["simulated"])

    def test_settings_do_not_enable_execution_by_default(self):
        result = self.broker.dispatch(ActionRequest("show_settings"))
        self.assertTrue(result.ok)
        self.assertFalse(result.data["execute"])
        self.assertEqual(result.data["provider"], "ollama")


if __name__ == "__main__":
    unittest.main()
