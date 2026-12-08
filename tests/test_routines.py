import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ios_ia.actions import ActionBroker, MemoryAppearanceStore
from ios_ia.models import ActionRequest
from ios_ia.permissions import PermissionPolicy
from ios_ia.planners import RuleBasedPlanner
from ios_ia.service import SystemService


class RoutineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"IOS_IA_CONFIG_DIR": self.tmp.name,
                                                "XDG_DATA_HOME": self.tmp.name})
        self.env.start()
        self.service = SystemService(ActionBroker(execute=True, appearance=MemoryAppearanceStore(),
                                                  wallpaper_applier=lambda p: None))
        self.asked = []

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def confirm(self, request):
        self.asked.append(request)
        return True

    def test_one_permission_for_the_whole_group(self):
        result = self.service.dispatch(ActionRequest("run_routine", {"name": "mode jeu"}), confirm=self.confirm)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(len(self.asked), 1)
        self.assertIn("thème rouge", self.asked[0].arguments["_apercu"])
        self.assertEqual(self.service.broker.appearance.theme(), "rouge")
        self.assertIn("Routine « jeu »", result.message)

    def test_refused_routine_changes_nothing(self):
        result = self.service.dispatch(ActionRequest("run_routine", {"name": "jeu"}), confirm=lambda r: False)
        self.assertTrue(result.data.get("cancelled"))
        self.assertEqual(self.service.broker.appearance.theme(), "orange")

    def test_denied_step_is_skipped_never_forced(self):
        policy_file = Path(self.tmp.name) / "perm.json"
        policy_file.write_text(json.dumps({"run_routine": "confirm", "set_theme": "deny",
                                           "set_wallpaper": "confirm", "system_status": "allow"}))
        self.service.policy = PermissionPolicy.from_file(policy_file)
        result = self.service.dispatch(ActionRequest("run_routine", {"name": "jeu"}), confirm=self.confirm)
        self.assertEqual(self.service.broker.appearance.theme(), "orange")
        self.assertIn("set_theme sauté", result.message)

    def test_routine_cannot_call_routine_or_unknown_action(self):
        Path(self.tmp.name, "routines.json").write_text(json.dumps({
            "boucle": {"etapes": [{"action": "run_routine", "arguments": {"name": "boucle"}}]},
            "piege": {"etapes": [{"action": "shell", "arguments": {"cmd": "rm -rf ~"}}]},
        }))
        for name in ("boucle", "piege"):
            result = self.service.dispatch(ActionRequest("run_routine", {"name": name}), confirm=self.confirm)
            self.assertFalse(result.ok)
        self.assertEqual(self.asked, [])

    def test_rules_planner(self):
        request = RuleBasedPlanner().plan("mode travail")
        self.assertEqual((request.name, request.arguments), ("run_routine", {"name": "travail"}))


if __name__ == "__main__":
    unittest.main()
