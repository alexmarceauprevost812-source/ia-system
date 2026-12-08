import tempfile
import unittest
from pathlib import Path

from ios_ia.actions import ActionBroker
from ios_ia.agent import Agent
from ios_ia.models import ActionRequest
from ios_ia.planners import RuleBasedPlanner
from ios_ia.service import SystemService
from ios_ia.terminal import TerminalIA


def make_agent(planner, broker):
    return Agent(planner, service=SystemService(broker=broker))


class StaticPlanner:
    def __init__(self, request=None):
        self.request = request or ActionRequest(
            "respond", {"message": "Bonjour, je suis l’IA."}
        )
        self.reset_count = 0

    def plan(self, text):
        return self.request

    def reset(self):
        self.reset_count += 1


class TerminalTests(unittest.TestCase):
    def make_terminal(self, agent, answers):
        self.outputs = []
        remaining_answers = iter(answers)

        def fake_input(prompt):
            self.outputs.append(prompt)
            return next(remaining_answers)

        terminal = TerminalIA(
            agent,
            input_fn=fake_input,
            output_fn=lambda message: self.outputs.append(message),
        )
        return terminal

    def test_welcome_help_and_quit(self):
        with tempfile.TemporaryDirectory() as directory:
            agent = make_agent(StaticPlanner(), ActionBroker(root=Path(directory)))
            terminal = self.make_terminal(agent, ["/aide", "/quitter"])
            self.assertEqual(terminal.run(), 0)
        text = "\n".join(self.outputs)
        self.assertIn("Terminal IA", text)
        self.assertIn("Aide du terminal IA", text)
        self.assertIn("/nouveau", text)

    def test_natural_language_request(self):
        with tempfile.TemporaryDirectory() as directory:
            agent = make_agent(StaticPlanner(), ActionBroker(root=Path(directory)))
            terminal = self.make_terminal(agent, ["Bonjour", "/quitter"])
            terminal.run()
        self.assertIn("Bonjour, je suis l’IA.", self.outputs)

    def test_new_conversation_resets_context(self):
        with tempfile.TemporaryDirectory() as directory:
            planner = StaticPlanner()
            agent = make_agent(planner, ActionBroker(root=Path(directory)))
            terminal = self.make_terminal(agent, ["/nouveau", "/quitter"])
            terminal.run()
        self.assertEqual(planner.reset_count, 1)

    def test_settings_command_does_not_call_ai(self):
        class FailingPlanner:
            def plan(self, text):
                raise AssertionError("L’IA ne doit pas être appelée")

        with tempfile.TemporaryDirectory() as directory:
            agent = make_agent(FailingPlanner(), ActionBroker(root=Path(directory)))
            terminal = self.make_terminal(agent, ["/etat", "/quitter"])
            terminal.run()
        self.assertTrue(any("IA : ollama" in line for line in self.outputs))

    def test_unknown_command_is_explained(self):
        with tempfile.TemporaryDirectory() as directory:
            agent = make_agent(StaticPlanner(), ActionBroker(root=Path(directory)))
            terminal = self.make_terminal(agent, ["/inconnue", "/quitter"])
            terminal.run()
        self.assertTrue(any("Commande inconnue" in line for line in self.outputs))

    def test_real_action_can_be_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            broker = ActionBroker(root=Path(directory), execute=True)
            planner = StaticPlanner(
                ActionRequest("open_application", {"name": "firefox"})
            )
            terminal = self.make_terminal(
                make_agent(planner, broker), ["Ouvre Firefox", "non", "/quitter"]
            )
            terminal.run()
        self.assertTrue(any("Action annulée" in line for line in self.outputs))

    def test_rule_based_terminal_works_offline(self):
        with tempfile.TemporaryDirectory() as directory:
            broker = ActionBroker(root=Path(directory), provider="regles")
            agent = make_agent(RuleBasedPlanner(), broker)
            terminal = self.make_terminal(agent, ["Ouvre Firefox", "/quitter"])
            terminal.run()
        self.assertTrue(any("Simulation : ouverture" in line for line in self.outputs))
    def test_journal_and_permissions_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            agent = make_agent(StaticPlanner(), ActionBroker(root=Path(directory)))
            terminal = self.make_terminal(
                agent, ["/etat", "/journal", "/permissions", "/quitter"]
            )
            terminal.run()
        text = "\n".join(self.outputs)
        self.assertIn("show_settings", text)
        self.assertIn("open_application : confirmation requise", text)


class PaletteTests(unittest.TestCase):
    def test_orange_codes_when_enabled(self):
        from ios_ia.terminal import Palette

        self.assertIn("38;2;255;122;0", Palette(True).accent("ios-ia"))
        self.assertIn("38;2;255;178;91", Palette(True).light("Salut"))

    def test_sky_blue_for_ollama(self):
        from ios_ia.terminal import Palette

        self.assertIn("38;2;135;206;250", Palette(True).sky("Salut"))

    def test_plain_text_when_disabled(self):
        from ios_ia.terminal import Palette

        self.assertEqual(Palette(False).accent("ios-ia"), "ios-ia")
        self.assertEqual(Palette(False).prompt("ios-ia > "), "ios-ia > ")


if __name__ == "__main__":
    unittest.main()
