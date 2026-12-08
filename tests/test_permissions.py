import json
from pathlib import Path
import tempfile
import unittest

from ios_ia.permissions import DEFAULT_PERMISSIONS, Permission, PermissionPolicy


class PermissionFileTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "configuration" / "permissions.json"

    def tearDown(self):
        self.folder.cleanup()

    def test_missing_file_is_created_with_current_policy(self):
        policy = PermissionPolicy.from_file(self.path)
        self.assertTrue(self.path.is_file())
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(
            data,
            {action: permission.value for action, permission in DEFAULT_PERMISSIONS.items()},
        )
        self.assertEqual(policy.for_action("respond"), Permission.ALLOW)
        self.assertEqual(policy.for_action("open_application"), Permission.CONFIRM)

    def test_action_omitted_from_existing_file_is_denied(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text('{"respond":"allow"}', encoding="utf-8")
        policy = PermissionPolicy.from_file(self.path)
        self.assertEqual(policy.for_action("respond"), Permission.ALLOW)
        self.assertEqual(policy.for_action("list_files"), Permission.DENY)
        self.assertEqual(policy.for_action("open_application"), Permission.DENY)

    def test_empty_file_policy_denies_every_action(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{}", encoding="utf-8")
        policy = PermissionPolicy.from_file(self.path)
        for action in DEFAULT_PERMISSIONS:
            self.assertEqual(policy.for_action(action), Permission.DENY)

    def test_invalid_permission_value_is_rejected(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text('{"respond":"oui"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Permission invalide"):
            PermissionPolicy.from_file(self.path)


if __name__ == "__main__":
    unittest.main()
