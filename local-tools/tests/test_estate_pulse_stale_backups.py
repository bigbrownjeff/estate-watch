"""estate-pulse check G: stale backup markers roll up into one card."""
import importlib.util, json, os, tempfile, time, unittest
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("estate_pulse", os.path.join(HERE, "..", "estate-pulse.py"))
ep = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ep)


class StaleMarkers(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.now = time.time()

    def marker(self, name, hours_ago, raw=None):
        p = os.path.join(self.d, name)
        ts = datetime.fromtimestamp(self.now - hours_ago * 3600, timezone.utc).isoformat()
        with open(p, "w") as f:
            f.write(raw if raw is not None else json.dumps({"last_ok": ts}))
        return p

    def stale(self, paths):
        return [p for p, _ in ep.stale_markers(paths, self.now, 36)]

    def test_fresh_is_quiet(self):
        self.assertEqual(self.stale([self.marker("a", 5)]), [])

    def test_old_is_flagged(self):
        p = self.marker("a", 40)
        self.assertEqual(self.stale([p]), [p])

    def test_boundary_36h_is_not_stale(self):
        self.assertEqual(self.stale([self.marker("a", 35.9)]), [])

    def test_missing_and_unreadable_are_flagged(self):
        bad = self.marker("b", 1, raw="not json")
        gone = os.path.join(self.d, "gone")
        self.assertEqual(sorted(self.stale([bad, gone])), sorted([bad, gone]))

    def test_one_stale_among_fresh(self):
        old = self.marker("old", 50)
        self.assertEqual(self.stale([self.marker("a", 1), old, self.marker("c", 2)]), [old])

    def test_check_files_one_rolled_up_card(self):
        calls = []
        ep.file_card = lambda *a: calls.append(a)   # stub failtask
        cfg = {"pulse_backup_markers": [self.marker("o1", 50), self.marker("o2", 60), self.marker("f", 1)]}
        ep.check_stale_backups(cfg)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][3], "pulse:stale-backups")
        self.assertIn("2 stale", calls[0][1])

    def test_check_quiet_when_all_fresh(self):
        calls = []
        ep.file_card = lambda *a: calls.append(a)
        ep.check_stale_backups({"pulse_backup_markers": [self.marker("f", 1)]})
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
