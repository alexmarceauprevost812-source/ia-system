import unittest

from ios_ia.pouvoirs import AlertWatcher


class AlertTests(unittest.TestCase):
    def test_disk_alert_once_then_cooldown(self):
        now = [0.0]
        watcher = AlertWatcher(cooldown_s=1800, clock=lambda: now[0])
        stats = {"cpu": 5, "memory": 40, "disk_free_gb": 4.2, "cpu_temp": None, "gpu_temp": None}
        first = watcher.check(stats)
        self.assertEqual([a["key"] for a in first], ["disque"])
        self.assertEqual(first[0]["action"], "biggest_files")
        self.assertIn("4 Go", first[0]["message"])
        self.assertEqual(watcher.check(stats), [])
        now[0] = 1801
        self.assertEqual(len(watcher.check(stats)), 1)

    def test_cpu_must_stay_busy(self):
        watcher = AlertWatcher(clock=lambda: 0.0)
        busy = {"cpu": 99, "memory": 10, "disk_free_gb": 100}
        self.assertEqual(watcher.check(busy), [])
        self.assertEqual(watcher.check(busy), [])
        self.assertEqual([a["key"] for a in watcher.check(busy)], ["cpu"])

    def test_calm_computer_says_nothing(self):
        watcher = AlertWatcher(clock=lambda: 0.0)
        self.assertEqual(watcher.check({"cpu": 3, "memory": 30, "disk_free_gb": 59.7, "gpu_temp": 30}), [])


if __name__ == "__main__":
    unittest.main()
