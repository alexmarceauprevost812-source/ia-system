import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ios_ia.models import ActionRequest
from ios_ia.service_client import ServiceClient, ServiceError


class ServiceClientTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.permissions = self.root / "permissions.json"
        self.environment = patch.dict(os.environ, {"IOS_IA_CONFIG_DIR": str(self.root)})
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.folder.cleanup()

    def client(self, **kwargs):
        return ServiceClient(
            root=self.root,
            journal=":memory:",
            permissions=self.permissions,
            provider="regles",
            **kwargs,
        )

    def test_real_process_dispatches_and_exposes_read_only_queries(self):
        with self.client() as client:
            self.assertGreater(client.pid, 0)
            result = client.dispatch(ActionRequest("show_settings"), brain="regles")
            self.assertTrue(result.ok)
            self.assertEqual(result.data["provider"], "regles")
            self.assertEqual(client.state()["execute"], False)
            self.assertEqual(client.recent_actions(1)[0]["action"], "show_settings")
            self.assertEqual(client.permissions()["open_application"], "confirm")
            self.assertIsNone(client.verify_journal())
        self.assertTrue(self.permissions.is_file())

    def test_confirmation_crosses_process_boundary(self):
        # Le fichier est créé par le premier démarrage du service.
        with self.client():
            pass
        data = json.loads(self.permissions.read_text(encoding="utf-8"))
        data["set_theme"] = "confirm"
        self.permissions.write_text(json.dumps(data), encoding="utf-8")
        asked = []
        with self.client() as client:
            result = client.dispatch(
                ActionRequest("set_theme", {"theme": "vert"}),
                confirm=lambda request: asked.append(request) or True,
                brain="regles",
            )
        self.assertTrue(result.ok)
        self.assertEqual(result.data["status"], "reussie")
        self.assertEqual(asked[0].name, "set_theme")

    def test_refused_confirmation_never_launches_application(self):
        with self.client(execute=True) as client:
            result = client.dispatch(
                ActionRequest("open_application", {"name": "firefox"}),
                confirm=lambda request: False,
            )
        self.assertEqual(result.data["status"], "annulee")
        self.assertNotIn("pid", result.data)

    def test_invalid_permissions_fail_closed_at_startup(self):
        self.permissions.write_text("{invalide", encoding="utf-8")
        with self.assertRaises(ServiceError) as caught:
            self.client()
        self.assertIn("Permissions illisibles", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
