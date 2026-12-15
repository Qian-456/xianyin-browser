"""Independent legacy OSWorld split gate and local result accounting.

This module never loads questions, launches a model or imports the skill store.
A runner must use a fresh session in the supplied profile and reset the guest.
"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import statistics
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Callable

_CHECKER = "f040110591d4a6a5110d3781ee4d4d138c1ac9390e0413d0a16d9933223c59c8"
_MANIFEST = "341c6b140e7c872080fab99ea3caec9d60039b56c46fbf9d7aeaced7d9d0b82e"
_SOURCE = "47c54203369bd438abf279f6b9836bffc5aa43de6cbaccdfed546993f3fe9149"


def _checked_manifest(osworld_dir):
    root = Path(osworld_dir).resolve(strict=True)
    checker = root / "desktop_split.cjs"
    if sha256(checker.read_bytes()).hexdigest() != _CHECKER:
        raise ValueError("unrecognized desktop split checker")
    # Checker assertion failures can contain private task IDs. Suppress both streams.
    result = subprocess.run(["node", str(checker), "check"], cwd=root, timeout=30,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode:
        raise ValueError("desktop split check failed")
    raw = (root / "desktop_split.json").read_bytes()
    if sha256(raw).hexdigest() != _MANIFEST:
        raise ValueError("unexpected desktop split revision")
    return json.loads(raw)


@dataclass(frozen=True)
class FrozenConfig:
    """Supply immutable version identifiers and hashes, never actual prompts or secrets."""
    commit: str
    model: str
    prompt_sha256: str
    tools: str
    mode: str
    budget: str
    environment: str
    scoring: str
    executor: str
    round_id: str

    def __post_init__(self):
        if not all(isinstance(v, str) and v.strip() for v in asdict(self).values()):
            raise ValueError("incomplete run configuration")
        if not re.fullmatch("[0-9a-f]{40}", self.commit):
            raise ValueError("full Git commit required")
        if not re.fullmatch("[0-9a-f]{64}", self.prompt_sha256):
            raise ValueError("frozen prompt hash required")
        if self.mode not in {"visual", "hybrid"}:
            raise ValueError("learning is disabled on benchmark tasks")


@dataclass(frozen=True)
class Task:
    app: str
    task_id: str = field(repr=False)


def load_split(osworld_dir, subset="train", *, stage_validation=False, config=None):
    if subset == "validation":
        if stage_validation is not True or not isinstance(config, FrozenConfig):
            raise ValueError("validation requires explicit stage and frozen configuration")
    elif subset != "train" or stage_validation:
        raise ValueError("only train or an explicit validation stage is allowed")
    data = _checked_manifest(osworld_dir)
    return tuple(Task(app, key) for app, ids in data[subset].items() for key in ids)


@dataclass(frozen=True)
class Attempt:
    task: Task
    config: FrozenConfig
    profile: Path
    learning: bool = field(default=False, init=False)
    reset_required: bool = field(default=True, init=False)


@dataclass(frozen=True)
class Result:
    status: str
    calls: int
    tokens: int
    cost_usd: float | None
    reason: str = ""

    def __post_init__(self):
        if self.status not in {"passed", "failed", "blocked", "unverified"}:
            raise ValueError("invalid outcome")
        if self.reason not in {"", "timeout", "access", "environment", "handoff",
                               "unsupported", "executor", "verification", "other"}:
            raise ValueError("use a normalized reason, never raw traces")
        if self.status == "blocked" and not self.reason:
            raise ValueError("missing block reason")
        if any(type(n) is not int or n < 0 for n in (self.calls, self.tokens)):
            raise ValueError("invalid usage counts")
        if self.cost_usd is not None and not (0 <= self.cost_usd < float("inf")):
            raise ValueError("invalid cost")


def _now():
    return datetime.now(timezone.utc).isoformat()


def _aggregate(tasks, records):
    rows = [records[t.task_id] for t in tasks if t.task_id in records]
    counts = Counter(r["status"] for r in rows)
    costs = [r["cost_usd"] for r in rows]
    return dict(total=len(tasks), attempted=len(rows), pending=len(tasks) - len(rows),
                passed=counts["passed"], failed=counts["failed"], blocked=counts["blocked"],
                unverified=counts["unverified"],
                pass_fraction_all=counts["passed"] / len(tasks) if tasks else None,
                blocked_by=dict(Counter(r["reason"] for r in rows if r["status"] == "blocked")),
                median_ms=statistics.median(r["elapsed_ms"] for r in rows) if rows else None,
                calls=sum(r["calls"] for r in rows), tokens=sum(r["tokens"] for r in rows),
                usage_incomplete=any(r["reason"] == "executor" for r in rows),
                cost_usd=None if None in costs else sum(costs))


class BenchmarkRun:
    """Single sequential run. Store the exclusive private log outside the checkout."""

    def __init__(self, osworld_dir, config, log_path, *, subset="train", stage_validation=False):
        if not isinstance(config, FrozenConfig):
            raise ValueError("a frozen configuration is required for result accounting")
        self.tasks = load_split(osworld_dir, subset, stage_validation=stage_validation, config=config)
        self._config = config
        self._records = {}
        self._started = set()
        self._log = Path(log_path).resolve()
        if self._log.is_relative_to(Path(__file__).resolve().parents[1]):
            raise ValueError("keep individual result logs outside the checkout")
        self._header = dict(dataset="OSWorld-legacy", source_sha256=_SOURCE,
                            split_sha256=_MANIFEST, subset=subset, started=_now(),
                            config=asdict(config))
        with self._log.open("x", encoding="utf-8") as log:
            print(json.dumps(self._header), file=log)

    def run_one(self, task_id, executor: Callable[[Attempt], Result]):
        task = next((task for task in self.tasks if task.task_id == task_id), None)
        if task is None or task_id in self._started:
            raise ValueError("task not in split or already attempted this round")
        self._started.add(task_id)
        started, tick = _now(), perf_counter()
        try:
            with TemporaryDirectory(prefix="xianyin-eval-") as fresh:
                outcome = executor(Attempt(task, self._config, Path(fresh)))
                if type(outcome) is not Result:
                    raise TypeError("expected a normalized result")
        except Exception:
            # Never log exception text. The executor may have spent money before failing.
            outcome = Result("unverified", 0, 0, None, "executor")
        row = dict(task_id=task_id, app=task.app, attempt=1, started=started, ended=_now(),
                   elapsed_ms=round(1000 * (perf_counter() - tick), 3), **asdict(outcome))
        with self._log.open("a", encoding="utf-8") as log:
            print(json.dumps(row), file=log)
        self._records[task_id] = row
        return outcome

    def summary(self):
        by_app = {app: _aggregate([t for t in self.tasks if t.app == app], self._records)
                  for app in sorted({t.app for t in self.tasks})}
        return {**deepcopy(self._header), "as_of": _now(), "by_app": by_app,
                "overall": _aggregate(self.tasks, self._records)}


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description="Check OSWorld legacy counts only")
    cli.add_argument("osworld_dir", type=Path)
    manifest = _checked_manifest(cli.parse_args().osworld_dir)
    print({name: sum(map(len, manifest[name].values()))
           for name in ("train", "validation", "historical")})
