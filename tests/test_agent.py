import tempfile
import unittest
from pathlib import Path

from ios_ia.actions import ActionBroker
from ios_ia.agent import Agent
from ios_ia.planners import PlanningError


class BrokenPlanner:
    def plan(self, text):
        raise PlanningError("IA indisponible pour le test")


class AgentTests(unittest.TestCase):
    def test_offline_fallback_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            broker = ActionBroker(root=Path(directory))
            agent = Agent(planner=BrokenPlanner(), broker=broker)
            result = agent.handle("Liste les fichiers")
            self.assertTrue(result.ok)
            self.assertEqual(result.warning, "IA indisponible pour le test")

    def test_general_conversation_reports_ai_unavailability(self):
        with tempfile.TemporaryDirectory() as directory:
            broker = ActionBroker(root=Path(directory))
            agent = Agent(planner=BrokenPlanner(), broker=broker)
            result = agent.handle("Bonjour, comment vas-tu ?")
            self.assertTrue(result.ok)
            self.assertIn("moteur hors ligne", result.message)
            self.assertIsNotNone(result.warning)


if __name__ == "__main__":
    unittest.main()
