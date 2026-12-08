import json
import subprocess
import unittest

from ios_ia.models import ActionRequest
from ios_ia.planners import ClaudePlanner, HybridPlanner, PlanningError


def fake_runner(stdout="", returncode=0, stderr=""):
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, returncode, stdout, stderr)

    run.calls = calls
    return run


def envelope(result, is_error=False):
    return json.dumps({"type": "result", "is_error": is_error, "result": result})


class FixedPlanner:
    def __init__(self, request=None, error=None, installed=True):
        self.request, self.error, self.installed = request, error, installed

    def available(self):
        return self.installed

    def plan(self, text):
        if self.error:
            raise PlanningError(self.error)
        return self.request


class ClaudePlannerTests(unittest.TestCase):
    def test_parses_claude_json_envelope(self):
        runner = fake_runner(envelope('{"action":"list_files","arguments":{"path":"."}}'))
        request = ClaudePlanner(runner=runner).plan("Liste les fichiers")
        self.assertEqual(request, ActionRequest("list_files", {"path": "."}))

    def test_sends_request_on_stdin_without_tools(self):
        runner = fake_runner(envelope('{"action":"respond","arguments":{"message":"Salut"}}'))
        ClaudePlanner(model="sonnet", runner=runner).plan("Bonjour")
        command, kwargs = runner.calls[0]
        self.assertEqual(kwargs["input"], "Bonjour")
        self.assertIn("-p", command)
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertEqual(command[command.index("--model") + 1], "sonnet")

    def test_nonzero_exit_raises_planning_error(self):
        runner = fake_runner(returncode=1, stderr="Not logged in")
        with self.assertRaises(PlanningError):
            ClaudePlanner(runner=runner).plan("Bonjour")

    def test_is_error_raises_planning_error(self):
        runner = fake_runner(envelope("Credit balance is too low", is_error=True))
        with self.assertRaises(PlanningError):
            ClaudePlanner(runner=runner).plan("Bonjour")

    def test_invalid_output_raises_planning_error(self):
        with self.assertRaises(PlanningError):
            ClaudePlanner(runner=fake_runner("pas du json")).plan("Bonjour")

    def test_remembers_conversation_until_reset(self):
        runner = fake_runner(envelope('{"action":"respond","arguments":{"message":"Salut"}}'))
        planner = ClaudePlanner(runner=runner)
        planner.plan("Je m'appelle Alex")
        planner.plan("Comment je m'appelle ?")
        self.assertIn("Je m'appelle Alex", runner.calls[1][1]["input"])
        planner.reset()
        planner.plan("Bonjour")
        self.assertEqual(runner.calls[2][1]["input"], "Bonjour")


class HybridPlannerTests(unittest.TestCase):
    def test_uses_first_brain_that_works(self):
        hello = ActionRequest("respond", {"message": "Salut"})
        hybrid = HybridPlanner(
            [FixedPlanner(error="crédit épuisé"), FixedPlanner(request=hello)]
        )
        self.assertEqual(hybrid.plan("Bonjour"), hello)
        self.assertEqual(hybrid.last_used, "fixed")

    def test_skips_brain_that_is_not_installed(self):
        hello = ActionRequest("respond", {"message": "Salut"})
        first = FixedPlanner(request=ActionRequest("show_settings"), installed=False)
        self.assertEqual(HybridPlanner([first, FixedPlanner(request=hello)]).plan("x"), hello)

    def test_reset_clears_every_brain(self):
        class Resettable(FixedPlanner):
            cleared = False

            def reset(self):
                self.cleared = True

        brains = [Resettable(), Resettable()]
        HybridPlanner(brains).reset()
        self.assertTrue(all(brain.cleared for brain in brains))

    def test_all_brains_failing_raises(self):
        hybrid = HybridPlanner([FixedPlanner(error="a"), FixedPlanner(error="b")])
        with self.assertRaises(PlanningError):
            hybrid.plan("Bonjour")


if __name__ == "__main__":
    unittest.main()


class ClaudeHorsDuPathTests(unittest.TestCase):
    def test_finds_claude_in_local_bin_without_path(self):
        import os
        import tempfile
        from pathlib import Path
        from unittest import mock

        from ios_ia.planners import ClaudePlanner

        with tempfile.TemporaryDirectory() as tmp:
            claude = Path(tmp) / ".local" / "bin" / "claude"
            claude.parent.mkdir(parents=True)
            claude.write_text("#!/bin/sh\n")
            claude.chmod(0o755)
            seen = {}

            def runner(command, **kwargs):
                seen["cmd"], seen["path"] = command[0], kwargs["env"]["PATH"]
                raise FileNotFoundError

            with mock.patch.dict(os.environ, {"PATH": "/usr/bin", "HOME": tmp}), \
                 mock.patch("ios_ia.planners.Path.home", lambda: Path(tmp)):
                planner = ClaudePlanner(runner=runner)
                self.assertTrue(planner.available())
                with self.assertRaises(Exception):
                    planner.plan("salut")
            self.assertEqual(seen["cmd"], str(claude))
            self.assertTrue(seen["path"].startswith(str(claude.parent)))


class VoieRapideTests(unittest.TestCase):
    def test_clear_command_skips_claude(self):
        from ios_ia.planners import HybridPlanner

        class Lent:
            appels = 0

            def plan(self, text):
                Lent.appels += 1
                return ActionRequest("respond", {"message": "lent"})

        hybride = HybridPlanner([Lent()])
        request = hybride.plan("mode jeu")
        self.assertEqual((request.name, hybride.last_used), ("run_routine", "regles"))
        self.assertEqual(Lent.appels, 0)
        # Une vraie question part toujours au cerveau.
        self.assertEqual(hybride.plan("raconte-moi une blague sur les camionneurs").name, "respond")
        self.assertEqual(Lent.appels, 1)


class ArreterTests(unittest.TestCase):
    def test_stopped_after_thinking_does_nothing(self):
        from ios_ia.agent import Agent

        class Planner:
            def plan(self, text):
                return ActionRequest("set_theme", {"theme": "rouge"})

        class Service:
            appels = []

            def dispatch(self, request, **kwargs):
                Service.appels.append(request)

        result = Agent(Planner(), Service()).handle("mode rouge", should_continue=lambda: False)
        self.assertTrue(result.data.get("cancelled"))
        self.assertEqual(Service.appels, [])
