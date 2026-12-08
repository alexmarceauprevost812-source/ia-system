import tempfile
import unittest
from unittest.mock import patch

from ios_ia.actions import ActionBroker
from ios_ia.models import ActionRequest


class WindowsApplicationTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.broker = ActionBroker(root=self.folder.name, execute=True, system="windows")

    def tearDown(self):
        self.folder.cleanup()

    def test_windows_has_its_own_allowlist(self):
        for name in ("notepad", "explorer", "edge", "code"):
            self.assertIn(name, self.broker.allowed_applications)
        self.assertNotIn("gedit", self.broker.allowed_applications)
        linux = ActionBroker(system="linux")
        self.assertNotIn("notepad", linux.allowed_applications)

    @patch("ios_ia.actions.shutil.which", return_value=r"C:\Windows\System32\notepad.exe")
    @patch("ios_ia.actions.subprocess.Popen")
    def test_notepad_opens_without_any_ai_argument(self, popen, which):
        popen.return_value.pid = 456
        result = self.broker.dispatch(ActionRequest("open_application", {"name": "notepad"}))
        self.assertTrue(result.ok)
        self.assertEqual(result.data["pid"], 456)
        self.assertEqual(popen.call_args.args[0], [r"C:\Windows\System32\notepad.exe"])

    @patch("ios_ia.actions.subprocess.Popen")
    def test_windows_path_is_refused(self, popen):
        result = self.broker.dispatch(
            ActionRequest("open_application", {"name": r"C:\Windows\System32\notepad.exe"})
        )
        self.assertFalse(result.ok)
        self.assertTrue(result.data["refused"])
        popen.assert_not_called()

    @patch("ios_ia.actions.subprocess.Popen")
    def test_extra_arguments_are_refused_even_when_empty(self, popen):
        for arguments in (
            {"name": "notepad", "args": []},
            {"name": "notepad document.txt"},
            {"name": "edge", "url": "https://example.com"},
        ):
            with self.subTest(arguments=arguments):
                result = self.broker.dispatch(ActionRequest("open_application", arguments))
                self.assertFalse(result.ok)
        popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
