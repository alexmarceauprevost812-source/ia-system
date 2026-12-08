import os
import tempfile
import time
import unittest
from pathlib import Path

from ios_ia import instance


@unittest.skipIf(os.name == "nt", "prise Unix")
class InstanceTests(unittest.TestCase):
    def test_second_window_sends_question_to_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ios-ia.sock"
            received = []
            self.assertFalse(instance.send_question("x", path))
            self.assertTrue(instance.listen(received.append, path))
            self.assertEqual(oct(path.stat().st_mode & 0o777), "0o600")
            self.assertFalse(instance.listen(received.append, path))  # déjà une fenêtre
            self.assertTrue(instance.send_question("range mes téléchargements", path))
            for _ in range(50):
                if "range mes téléchargements" in received:
                    break
                time.sleep(0.02)
            self.assertIn("range mes téléchargements", received)


if __name__ == "__main__":
    unittest.main()
