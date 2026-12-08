import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ios_ia import vue
from ios_ia.actions import ActionBroker, MemoryAppearanceStore
from ios_ia.agent import Agent
from ios_ia.models import ActionRequest
from ios_ia.planners import ClaudePlanner, CLAUDE_PROMPT, SYSTEM_PROMPT, HybridPlanner
from ios_ia.service import SystemService


def fake_capture():
    from PIL import Image

    path = vue._folder() / "ecran-test.png"
    Image.new("RGB", (40, 20), "white").save(path)
    return path


class VueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"IOS_IA_CONFIG_DIR": self.tmp.name})
        self.env.start()
        self.cap = mock.patch.object(vue, "capture", fake_capture)
        self.cap.start()
        self.service = SystemService(ActionBroker(execute=True, appearance=MemoryAppearanceStore(),
                                                  wallpaper_applier=lambda p: None))
        self.asked = []

    def tearDown(self):
        self.cap.stop()
        self.env.stop()
        self.tmp.cleanup()

    def look(self, brain="claude", confirm="yes"):
        def yes(r):
            self.asked.append(r)
            return True
        return self.service.dispatch(ActionRequest("look_screen", {"question": "c'est quoi ce message ?"}),
                                     confirm=yes if confirm == "yes" else confirm, brain=brain)

    def test_only_claude(self):
        for brain in ("ollama", "regles", "bouton", None):
            self.assertIn("Seul Claude", self.look(brain).message)
        self.assertEqual(self.asked, [])

    def test_person_sees_the_image_first(self):
        result = self.look()
        self.assertEqual(len(self.asked), 1)
        shown = self.asked[0].arguments
        self.assertTrue(Path(shown["_image"]).exists())
        self.assertEqual(shown["_defi"], "oui")
        self.assertIn("EXACTEMENT", shown["_apercu"])
        self.assertEqual(result.data["capture"], shown["_image"])

    def test_refused_means_deleted(self):
        result = self.look(confirm=lambda r: (self.asked.append(r), False)[1])
        self.assertIn("pas été montré", result.message)
        self.assertFalse(Path(self.asked[0].arguments["_image"]).exists())

    def test_no_human_no_capture(self):
        result = self.look(confirm=None)
        self.assertFalse(result.ok)
        self.assertEqual(list(vue._folder().glob("*.png")), [])

    def test_agent_sends_then_forgets_and_marks_untrusted(self):
        seen = {}

        class Planner:
            last_used = "claude"

            def plan(self, text):
                return ActionRequest("look_screen", {"question": text})

            def look(self, image, question):
                seen["exists"] = Path(image).exists()
                seen["question"] = question
                return "Je vois une fenêtre d'erreur."

        agent = Agent(Planner(), self.service)
        result = agent.handle("c'est quoi l'erreur à l'écran ?", confirm=lambda r: True)
        self.assertTrue(result.ok)
        self.assertIn("fenêtre d'erreur", result.message)
        self.assertTrue(seen["exists"])
        self.assertEqual(list(vue._folder().glob("*.png")), [])
        self.assertTrue(agent.untrusted)

    def test_plain_text(self):
        self.assertEqual(vue.plain("- **À gauche**, tape `oui`\n## Titre"), "• À gauche, tape oui\nTitre")

    def test_prompt(self):
        self.assertIn("look_screen", CLAUDE_PROMPT)
        self.assertNotIn("look_screen", SYSTEM_PROMPT)


class ClaudeLookTests(unittest.TestCase):
    def test_image_goes_without_tools(self):
        calls = {}

        def runner(command, **kwargs):
            calls["command"] = command
            calls["input"] = kwargs["input"]
            out = "\n".join([json.dumps({"type": "system"}),
                             json.dumps({"type": "result", "result": "Un bureau orange.", "is_error": False})])
            return mock.Mock(returncode=0, stdout=out, stderr="")

        with tempfile.TemporaryDirectory() as tmp:
            from PIL import Image

            image = Path(tmp) / "e.png"
            Image.new("RGB", (8, 8)).save(image)
            planner = ClaudePlanner(executable="/bin/true", runner=runner)
            self.assertEqual(planner.look(image, "que vois-tu ?"), "Un bureau orange.")
            self.assertEqual(HybridPlanner([planner]).look(image, "x"), "Un bureau orange.")
        command = calls["command"]
        self.assertIn("--tools", command)
        self.assertEqual(command[command.index("--tools") + 1], "")
        message = json.loads(calls["input"])
        kinds = [block["type"] for block in message["message"]["content"]]
        self.assertEqual(kinds, ["image", "text"])
        self.assertIn("pas fiable", planner.history[-1]["content"])


if __name__ == "__main__":
    unittest.main()
