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


class WindowsChannelTests(unittest.TestCase):
    def test_tcp_channel_with_secret(self):
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ, {"LOCALAPPDATA": tmp}), \
             mock.patch.object(instance, "_use_tcp", lambda: True):
            received = []
            self.assertFalse(instance.send_question(instance.OPEN))
            self.assertTrue(instance.listen(received.append))
            self.assertFalse(instance.listen(received.append))      # pas de 2e pastille
            self.assertTrue(instance.send_question(instance.OPEN))
            for _ in range(50):
                if instance.OPEN in received:
                    break
                time.sleep(0.02)
            self.assertIn(instance.OPEN, received)
            # Sans le bon secret, rien n'est accepté.
            import json, socket
            port = json.loads((Path(tmp) / "ios-ia" / "ilot.port").read_text())["port"]
            with socket.create_connection(("127.0.0.1", port)) as c:
                c.sendall(json.dumps({"secret": "faux", "question": "mode jeu"}).encode())
            time.sleep(0.2)
            self.assertNotIn("mode jeu", received)
