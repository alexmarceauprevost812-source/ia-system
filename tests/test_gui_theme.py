import unittest

from ios_ia.gui_theme import (
    BRAIN_STYLES,
    COLORS,
    TEMP_BACKGROUNDS,
    brain_from_agent,
    brain_style,
    journal_rows,
)


class FakePlanner:
    last_used = None


class FakeAgent:
    def __init__(self, planner):
        self.planner = planner


class GuiThemeTests(unittest.TestCase):
    def test_claude_is_orange(self):
        label, color = brain_style("claude")
        self.assertEqual(label, "Claude")
        self.assertEqual(color, COLORS["accent"])
        self.assertEqual(color.lower(), "#ff7a00")

    def test_ollama_is_sky_blue(self):
        label, color = brain_style("ollama")
        self.assertEqual(label, "Ollama")
        self.assertEqual(color, COLORS["ollama"])
        self.assertEqual(color.lower(), "#87cefa")

    def test_hybrid_uses_the_active_brain(self):
        hybrid = FakePlanner()
        hybrid.last_used = "ollama"
        self.assertEqual(brain_from_agent(FakeAgent(hybrid)), "ollama")

    def test_temporary_backgrounds_are_solid_colors(self):
        self.assertGreaterEqual(len(TEMP_BACKGROUNDS), 3)
        for name, color in TEMP_BACKGROUNDS:
            self.assertTrue(name)
            self.assertRegex(color, r"^#[0-9A-Fa-f]{6}$")

    def test_journal_rows_are_newest_first_and_hide_messages(self):
        events = [
            {
                "timestamp": "2026-12-08T01:00:00+00:00",
                "action": "show_settings",
                "arguments": {},
                "status": "reussie",
                "brain": "regles",
            },
            {
                "timestamp": "2026-12-08T01:01:02+00:00",
                "action": "open_application",
                "arguments": {"name": "firefox"},
                "status": "simulee",
                "brain": "ollama",
            },
        ]
        rows = journal_rows(events)
        from datetime import datetime, timezone

        expected = datetime(2026, 12, 8, 1, 1, 2, tzinfo=timezone.utc).astimezone().strftime("%H:%M")
        self.assertEqual(rows[0]["time"], expected)  # heure locale, pas UTC
        self.assertEqual(rows[0]["detail"], "firefox")
        self.assertNotIn("message", rows[0])

    def test_every_brain_has_a_color(self):
        for name in ("claude", "ollama", "regles", "hybride"):
            self.assertIn(name, BRAIN_STYLES)
            self.assertRegex(BRAIN_STYLES[name][1], r"^#[0-9A-Fa-f]{6}$")


class UserThemeTests(unittest.TestCase):
    def test_gui_follows_user_theme_but_ollama_stays_sky_blue(self):
        from ios_ia import gui_theme

        original = dict(gui_theme.COLORS), dict(gui_theme.BRAIN_STYLES)
        try:
            gui_theme.apply_user_theme("vert")
            self.assertEqual(gui_theme.COLORS["accent"], "#39FF14")
            self.assertEqual(gui_theme.brain_style("claude")[1], "#39FF14")
            self.assertEqual(gui_theme.brain_style("ollama")[1], "#87CEFA")
        finally:
            gui_theme.COLORS.clear(); gui_theme.COLORS.update(original[0])
            gui_theme.BRAIN_STYLES.clear(); gui_theme.BRAIN_STYLES.update(original[1])

    def test_journal_labels_personalization_actions(self):
        from ios_ia.gui_theme import journal_rows

        rows = journal_rows(
            [{"timestamp": "2026-12-08T02:00:00", "action": "set_theme",
              "arguments": {"theme": "vert"}, "status": "reussie", "brain": "claude"}]
        )
        self.assertEqual(rows[0]["action"], "thème")
        self.assertEqual(rows[0]["detail"], "vert")


if __name__ == "__main__":
    unittest.main()
