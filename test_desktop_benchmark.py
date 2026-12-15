"""Local synthetic tasks only. No production manifest, questions, guest or model."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from desktop.benchmark import BenchmarkRun, FrozenConfig, Result, load_split


CONFIG = FrozenConfig("1" * 40, "stub", "a" * 64, "test-v1", "hybrid", "one-call",
                      "synthetic", "check-v1", "local-stub", "round-1")
FAKE = {"train": {"writer": ["a", "b"], "calc": ["c", "d"]},
        "validation": {"writer": ["holdout"]}, "historical": {"web": ["legacy"]}}


class BenchmarkTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root / "synthetic.jsonl"
        mock = patch("desktop.benchmark._checked_manifest", return_value=FAKE)
        self.manifest = mock.start()
        self.addCleanup(mock.stop)

    def test_legacy_group_gate(self):
        for subset in ("validation", "historical", "v2.1", "all"):
            with self.assertRaises(ValueError):
                load_split(self.root, subset)
        with self.assertRaises(ValueError):
            load_split(self.root, "validation", stage_validation=True)
        with self.assertRaises(ValueError):
            load_split(self.root, "validation", config=CONFIG)
        self.manifest.assert_not_called()
        self.assertEqual([t.task_id for t in load_split(self.root)], list("abcd"))
        stage = BenchmarkRun(self.root, CONFIG, self.log, subset="validation",
                             stage_validation=True)
        self.assertEqual([t.task_id for t in stage.tasks], ["holdout"])
        with self.assertRaises(ValueError):
            stage.run_one("a", lambda _: self.fail())

    def test_invalid_frozen_config(self):
        for key in CONFIG.__dataclass_fields__:
            with self.assertRaises(ValueError):
                replace(CONFIG, **{key: " "})
        for invalid in (dict(mode="learning"), dict(commit="main"), dict(prompt_sha256="latest")):
            with self.assertRaises(ValueError):
                replace(CONFIG, **invalid)

    def test_fresh_session_usage_and_groups(self):
        session = BenchmarkRun(self.root, CONFIG, self.log)
        profiles = []

        def execute(req):
            profiles.append((req.profile, req.reset_required, req.learning))
            self.assertEqual(list(req.profile.iterdir()), [])
            (req.profile / "scratch").write_text("dummy")
            return Result("passed", 2, 10, .02)
        self.assertEqual(session.run_one("a", execute).status, "passed")
        self.assertEqual(session.run_one("b", execute).status, "passed")
        self.assertNotEqual(profiles[0][0], profiles[1][0])
        for path, reset, learning in profiles:
            self.assertFalse(path.exists())
            self.assertTrue(reset)
            self.assertFalse(learning)
        session.run_one("c", lambda _: Result("blocked", 1, 3, 0, "access"))
        with self.assertRaises(ValueError):
            session.run_one("c", execute)
        with self.assertRaises(ValueError):
            session.run_one("legacy", execute)
        s = session.summary()
        self.assertEqual(s["by_app"]["calc"]["blocked_by"], {"access": 1})
        self.assertEqual(s["by_app"]["writer"]["passed"], 2)
        for key, value in dict(total=4, attempted=3, pending=1, pass_fraction_all=.5,
                               calls=5, tokens=23, cost_usd=.04).items():
            self.assertEqual(s["overall"][key], value)
        self.assertNotIn("task_id", repr(s))
        self.assertEqual(len(self.log.read_text().splitlines()), 4)
        with self.assertRaises(FileExistsError):
            BenchmarkRun(self.root, CONFIG, self.log)

    def test_private_failure_details(self):
        session = BenchmarkRun(self.root, CONFIG, self.log)

        def crash(_):
            raise ValueError("private text")
        self.assertEqual(session.run_one("d", crash).status, "unverified")
        self.assertNotIn("private text", self.log.read_text())
        overall = session.summary()["overall"]
        self.assertIsNone(overall["cost_usd"])
        self.assertTrue(overall["usage_incomplete"])
        with self.assertRaises(ValueError):
            Result("blocked", 1, 1, 0, "private text")


class CheckerTest(unittest.TestCase):
    @patch("desktop.benchmark.subprocess.run")
    def test_reject_wrong_checker(self, node):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "desktop_split.cjs").write_text("synthetic")
            with self.assertRaises(ValueError):
                load_split(tmp)
        node.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
