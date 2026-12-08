import os
import tempfile
import time
import unittest
import zipfile
from datetime import date, datetime
from pathlib import Path

from ios_ia import recherche
from ios_ia.planners import RuleBasedPlanner

TODAY = date(2026, 12, 8)


def touch(path: Path, when: date, data: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    stamp = datetime(when.year, when.month, when.day, 12).timestamp()
    os.utime(path, (stamp, stamp))
    return path


class ParseTests(unittest.TestCase):
    def test_photo_of_truck_last_winter(self):
        d = recherche.parse("la photo du camion de l'hiver passé", TODAY)
        self.assertEqual(d.kind, "image")
        self.assertEqual(d.words, ["camion"])
        self.assertEqual((d.start, d.end), (date(2025, 12, 1), date(2026, 3, 20)))

    def test_last_week_videos_and_months(self):
        d = recherche.parse("les vidéos de la semaine dernière", TODAY)
        self.assertEqual((d.kind, d.start, d.end), ("video", date(2026, 11, 30), date(2026, 12, 6)))
        d = recherche.parse("ma facture d'octobre", TODAY)
        self.assertEqual((d.words, d.start, d.end), (["facture"], date(2026, 10, 1), date(2026, 10, 31)))

    def test_possessive_son_is_not_music(self):
        self.assertIsNone(recherche.parse("son CV", TODAY).kind)


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        touch(self.home / "Images" / "truck-janvier.jpg", date(2026, 1, 15))
        touch(self.home / "Images" / "camion-ete.jpg", date(2026, 7, 2))
        touch(self.home / "Images" / "IMG_4521.jpg", date(2026, 2, 3))
        doc = self.home / "Documents" / "papiers" / "2026-a.docx"
        doc.parent.mkdir(parents=True)
        with zipfile.ZipFile(doc, "w") as z:
            z.writestr("word/document.xml", "<w:t>Curriculum vitae — Alex, camionneur</w:t>")
        touch(self.home / "Documents" / "notes.txt", date(2026, 5, 1), "liste d'épicerie".encode())

    def tearDown(self):
        self.tmp.cleanup()

    def test_synonym_and_season(self):
        found = recherche.search(recherche.parse("photo du camion de l'hiver passé", TODAY), [self.home])
        names = [p.name for p, _m, _w in found]
        self.assertEqual(names[0], "truck-janvier.jpg")
        self.assertNotIn("camion-ete.jpg", names)

    def test_content_of_documents(self):
        found = recherche.search(recherche.parse("mon CV", TODAY), [self.home])
        self.assertEqual([p.name for p, _m, _w in found], ["2026-a.docx"])
        self.assertIn("contenu", found[0][2])

    def test_kind_and_period_without_words(self):
        message, count = recherche.answer("mes photos de l'hiver passé", [self.home], TODAY)
        self.assertEqual(count, 2)
        self.assertIn("IMG_4521.jpg", message)

    def test_rules_planner(self):
        request = RuleBasedPlanner().plan("montre-moi les photos de l'été passé")
        self.assertEqual(request.name, "find_files")


if __name__ == "__main__":
    unittest.main()
