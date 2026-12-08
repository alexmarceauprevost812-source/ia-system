import os
import tempfile
import unittest
from pathlib import Path

from ios_ia import liens


class LiensTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "Test Plan").mkdir()
        (self.base / "Test Plan" / "notes.txt").write_text("bonjour")
        (self.base / "installe.exe").write_bytes(b"MZ")
        (self.base / "script.sh").write_text("echo")

    def tearDown(self):
        self.tmp.cleanup()

    def test_finds_existing_paths_even_with_spaces_and_words_after(self):
        text = (f"✓ $ New-Item\nRépertoire : {self.base}/Test Plan\n"
                f"Le fichier {self.base}/Test Plan/notes.txt est prêt. Et {self.base}/nexiste-pas.")
        found = liens.find_paths(text)
        self.assertIn(self.base / "Test Plan", found)
        self.assertIn(self.base / "Test Plan" / "notes.txt", found)
        self.assertNotIn(self.base / "nexiste-pas", found)

    def test_trailing_punctuation(self):
        found = liens.find_paths(f"Ouvre « {self.base}/Test Plan ».")
        self.assertEqual(found, [self.base / "Test Plan"])

    def test_no_paths(self):
        self.assertEqual(liens.find_paths("Bonjour ! Rien ici."), [])
        self.assertEqual(liens.find_paths(""), [])

    def test_click_never_runs_a_program(self):
        opened = []
        opener = lambda target, select: opened.append((target, select))  # noqa: E731
        liens.open_link(self.base / "installe.exe", opener=opener)
        liens.open_link(self.base / "script.sh", opener=opener)
        self.assertEqual(opened[0], (self.base, self.base / "installe.exe"))
        self.assertEqual(opened[1], (self.base, self.base / "script.sh"))
        opened.clear()
        liens.open_link(self.base / "Test Plan" / "notes.txt", opener=opener)
        liens.open_link(self.base / "Test Plan", opener=opener)
        self.assertEqual(opened, [(self.base / "Test Plan" / "notes.txt", None), (self.base / "Test Plan", None)])

    def test_missing(self):
        self.assertIn("Introuvable", liens.open_link(self.base / "rien.txt", opener=lambda t, s: None))

    def test_labels(self):
        self.assertTrue(liens.label(self.base / "Test Plan").startswith("📂"))
        self.assertTrue(liens.label(self.base / "Test Plan" / "notes.txt").startswith("📄"))
        self.assertTrue(liens.label(self.base / "installe.exe").startswith("📁"))


if __name__ == "__main__":
    unittest.main()
