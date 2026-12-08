import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from ios_ia.actions import ActionBroker
from ios_ia.agent import Agent
from ios_ia.models import ActionRequest
from ios_ia.planners import OllamaPlanner, PlanningError
from ios_ia.service import SystemService


class BrokenPlanner:
    def plan(self, text):
        raise PlanningError("IA indisponible pour le test")


class AgentTests(unittest.TestCase):
    def test_offline_fallback_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            broker = ActionBroker(root=Path(directory))
            agent = Agent(planner=BrokenPlanner(), service=SystemService(broker=broker))
            result = agent.handle("Liste les fichiers")
            self.assertTrue(result.ok)
            self.assertEqual(result.warning, "IA indisponible pour le test")

    def test_general_conversation_reports_ai_unavailability(self):
        with tempfile.TemporaryDirectory() as directory:
            broker = ActionBroker(root=Path(directory))
            agent = Agent(planner=BrokenPlanner(), service=SystemService(broker=broker))
            result = agent.handle("Bonjour, comment vas-tu ?")
            self.assertTrue(result.ok)
            self.assertIn("moteur hors ligne", result.message)
            self.assertIsNotNone(result.warning)

    def test_real_action_can_be_cancelled_by_user(self):
        class OpenPlanner:
            def plan(self, text):
                return ActionRequest("open_application", {"name": "firefox"})

        with tempfile.TemporaryDirectory() as directory:
            broker = ActionBroker(root=Path(directory), execute=True)
            agent = Agent(planner=OpenPlanner(), service=SystemService(broker=broker))
            with patch("ios_ia.actions.subprocess.Popen") as popen:
                result = agent.handle("Ouvre Firefox", confirm=lambda request: False)
            self.assertTrue(result.data["cancelled"])
            popen.assert_not_called()

    def test_reset_clears_ollama_history(self):
        planner = OllamaPlanner()
        planner.history = [{"role": "user", "content": "Bonjour"}]
        agent = Agent(planner=planner, service=SystemService(broker=ActionBroker()))
        agent.reset()
        self.assertEqual(planner.history, [])


if __name__ == "__main__":
    unittest.main()
