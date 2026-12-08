import unittest
from unittest import mock

from ios_ia import lanceur
from ios_ia.actions import ActionBroker
from ios_ia.models import ActionRequest
from ios_ia.planners import RuleBasedPlanner


class OuvrirClaudeTests(unittest.TestCase):
    def test_rules(self):
        planner = RuleBasedPlanner()
        self.assertEqual(planner.plan("ouvre Claude").arguments, {"name": "claude"})
        self.assertEqual(planner.plan("lance claude code").arguments, {"name": "claude-code"})

    def test_browser_when_no_desktop_app(self):
        opened = []
        with mock.patch.object(lanceur, "claude_desktop", lambda: None), \
             mock.patch("webbrowser.open", opened.append):
            result = ActionBroker(execute=True).dispatch(ActionRequest("open_application", {"name": "claude"}))
        self.assertTrue(result.ok)
        self.assertEqual(opened, ["https://claude.ai/new"])

    def test_simulation_opens_nothing(self):
        with mock.patch("webbrowser.open", lambda url: self.fail("rien ne doit s'ouvrir")):
            result = ActionBroker(execute=False).dispatch(ActionRequest("open_application", {"name": "claude"}))
        self.assertTrue(result.data["simulated"])


if __name__ == "__main__":
    unittest.main()
