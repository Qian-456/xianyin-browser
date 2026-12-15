"""Synthetic local skills. No desktop, external service or benchmark required."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from desktop.learning import SkillStore


KEY = ("notepad.exe", "11.1", "local", "replace_line")
ROUTE = ("win32", "visual")


class Skills(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "local" / "skills.sqlite"
        self.store = SkillStore(self.path)
        self.addCleanup(self.store.close)

    def test_cross_process_replay_binds_fresh_values(self):
        self.assertIsNone(self.store.lookup(*KEY))
        self.store.record(*KEY, ROUTE, 12)
        plan = self.store.plan(*KEY)
        self.assertEqual(plan.bind(0, "initial")[1], ("replace_line", 0, "initial"))
        self.store.close()
        # Explicit import root prevents mistakenly testing the unsynchronized prototype.
        code = """from desktop.learning import SkillStore
import sys
s=SkillStore(sys.argv[1])
plan=s.plan('NOTEPAD.EXE','11.1','local','replace_line')
print(plan.channels)
print(plan.bind(7,'replacement only in memory'))
s.close()"""
        output = subprocess.check_output([sys.executable, "-B", "-c", code, str(self.path)],
                                         cwd=Path(__file__).parent, text=True)
        self.assertEqual(output.splitlines(), [str(ROUTE), str((
            ("observe",), ("replace_line", 7, "replacement only in memory"),
            ("verify_line", 7, "replacement only in memory")))])
        data = self.path.read_bytes()
        for value in (b"initial", b"replacement only in memory"):
            self.assertNotIn(value, data)

    def test_scope_and_intent(self):
        self.store.record(*KEY, ROUTE, 1)
        self.assertIsNone(self.store.plan("other.exe", *KEY[1:]))
        self.assertIsNone(self.store.plan(KEY[0], "11.2", *KEY[2:]))
        inspect = (*KEY[:3], "inspect")
        self.assertIsNone(self.store.plan(*inspect))
        self.store.record(*inspect, ("uia",), 2)
        self.assertEqual(self.store.plan(*inspect).bind(), (("observe",),))
        with self.assertRaises(ValueError):
            self.store.plan(*inspect).bind(0, "unexpected")
        for bad in ((r"C:\docs\file.txt", *KEY[1:]), (*KEY[:2], "validation", KEY[-1]),
                    (*KEY[:3], "run")):
            with self.assertRaises(ValueError):
                self.store.record(*bad, ROUTE, 1)

    def test_invalid_parameters(self):
        for route in ((), ("unsafe",), ("uia", "uia")):
            with self.assertRaises(ValueError):
                self.store.record(*KEY, route, 1)
        for ms in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                self.store.record(*KEY, ROUTE, ms)
        self.assertEqual(self.store.list_skills(), [])
        self.store.record(*KEY, ROUTE, 1)
        for args in ((False, "test"), (-1, "test"), (1, "a\nb"), (0, "\0")):
            with self.assertRaises(ValueError):
                self.store.plan(*KEY).bind(*args)

    def test_invalidate_repair_and_purge(self):
        self.store.record(*KEY, ROUTE, 16)
        self.store.record(*KEY, ROUTE, 12)
        self.assertEqual(self.store.list_skills()[0]["mean_ms"], 14)
        self.store.invalidate(*KEY)
        self.assertIsNone(self.store.lookup(*KEY))
        self.store.record(*KEY, ("uia",), 5)
        self.assertEqual(self.store.lookup(*KEY), ("uia",))
        self.assertIn("verify_line $index $value", self.store.markdown())
        self.assertEqual([(s["revision"], s["active"], s["successes"])
                          for s in self.store.list_skills()], [(1, False, 2), (2, True, 1)])
        self.store.clear()
        self.assertEqual(self.store.list_skills(), [])
        self.assertIsNone(self.store.lookup(*KEY))

    def test_corruption_fails_closed(self):
        self.store.record(*KEY, ROUTE, 3)
        db = sqlite3.connect(self.path)
        try:
            for col, broken in (("steps", '[["replace_line"]]'), ("route", '["shell"]'),
                                ("route", "not json")):
                db.execute(f"UPDATE desktop_skills SET {col}=?", (broken,))
                db.commit()
                self.assertIsNone(self.store.plan(*KEY))
                self.store.record(*KEY, ROUTE, 4)
                self.assertEqual(self.store.lookup(*KEY), ROUTE)
        finally:
            db.close()

    def test_worker_threads(self):
        with ThreadPoolExecutor(max_workers=2) as workers:
            list(workers.map(lambda ms: self.store.record(*KEY, ROUTE, ms), range(10)))
        self.assertEqual(self.store.list_skills()[0]["successes"], 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
