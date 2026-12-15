"""Local verified desktop skills. Persist action shapes, never action arguments."""
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import sqlite3
from threading import RLock

_TEMPLATES = {
    "inspect": (("observe",),),
    "replace_line": (("observe",), ("replace_line", "$index", "$value"),
                     ("verify_line", "$index", "$value")),
}
_CHANNELS = frozenset(("win32", "uia", "visual"))


def _key(app, version, scope, intent):
    # Only identifiers supplied by the host. Never use titles, file names or prompts.
    if (scope != "local" or intent not in _TEMPLATES or
            not all(isinstance(x, str) and re.fullmatch(r"[\w.-]{1,64}", x)
                    for x in (app, version))):
        raise ValueError("invalid desktop skill scope")
    return app.casefold(), version, scope, intent


def _route(channels):
    if (not isinstance(channels, (list, tuple)) or not channels or
            not all(isinstance(c, str) and c in _CHANNELS for c in channels) or
            len(set(channels)) != len(channels)):
        raise ValueError("invalid desktop adapter preference")
    return tuple(channels)


@dataclass(frozen=True)
class Workflow:
    intent: str
    channels: tuple[str, ...]

    @property
    def steps(self):
        return _TEMPLATES[self.intent]

    def bind(self, index=None, value=None):
        """Create an in-memory proposal. The caller still checks target and permissions."""
        if self.intent == "inspect":
            if index is not None or value is not None:
                raise ValueError("inspect takes no arguments")
            return self.steps
        if (type(index) is not int or index < 0 or not isinstance(value, str) or
                any(c in value for c in "\r\n\0")):
            raise ValueError("expected a zero-based index and a single line")
        args = {"$index": index, "$value": value}
        return tuple((op, *(args[a] for a in fields)) for op, *fields in self.steps)


class SkillStore:
    """Each key has at most one current revision. Invalidated routes stay retired."""

    def __init__(self, path: Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._db as db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS desktop_skills (
                app TEXT, version TEXT, scope TEXT, intent TEXT, revision INTEGER,
                route TEXT, steps TEXT, successes INTEGER, total_ms REAL, active INTEGER,
                PRIMARY KEY(app,version,scope,intent,revision))""")

    def _latest(self, key):
        return self._db.execute("""
            SELECT * FROM desktop_skills WHERE app=? AND version=? AND scope=? AND intent=?
            ORDER BY revision DESC LIMIT 1""", key).fetchone()

    @staticmethod
    def _decode(row):
        if not row or not row["active"]:
            return None
        try:
            workflow = Workflow(row["intent"], _route(json.loads(row["route"])))
            if row["steps"] == json.dumps(workflow.steps):
                return workflow
        except (KeyError, TypeError, ValueError):
            pass
        # Old or damaged templates must never weaken verification.
        return None

    def plan(self, app, version, scope, intent):
        with self._lock:
            return self._decode(self._latest(_key(app, version, scope, intent)))

    def lookup(self, app, version, scope, intent) -> tuple[str, ...] | None:
        plan = self.plan(app, version, scope, intent)
        return plan.channels if plan else None

    def record(self, app, version, scope, intent, channels, elapsed_ms):
        """Call only after the live executor verified the complete local task."""
        key = _key(app, version, scope, intent)
        plan = Workflow(intent, _route(channels))
        if not math.isfinite(elapsed_ms) or elapsed_ms < 0:
            raise ValueError("expected finite, non-negative duration")
        with self._lock, self._db as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._latest(key)
            if self._decode(row) == plan:
                db.execute("""UPDATE desktop_skills SET successes=successes+1,
                    total_ms=total_ms+? WHERE app=? AND version=? AND scope=?
                    AND intent=? AND revision=?""", (elapsed_ms, *key, row["revision"]))
                return
            revision = row["revision"] + 1 if row else 1
            if row:
                db.execute("""UPDATE desktop_skills SET active=0 WHERE
                    app=? AND version=? AND scope=? AND intent=? AND active=1""", key)
            db.execute("""INSERT INTO desktop_skills VALUES (?,?,?,?,?,?,?,1,?,1)""",
                       (*key, revision, json.dumps(plan.channels),
                        json.dumps(plan.steps), elapsed_ms))

    def invalidate(self, app, version, scope, intent):
        with self._lock, self._db as db:
            db.execute("""UPDATE desktop_skills SET active=0 WHERE
                app=? AND version=? AND scope=? AND intent=? AND active=1""",
                       _key(app, version, scope, intent))

    def list_skills(self):
        with self._lock:
            rows = self._db.execute("""
                SELECT * FROM desktop_skills ORDER BY app, version, scope, intent, revision
                """).fetchall()
        result = []
        for row in rows:
            plan = self._decode(row)
            result.append(dict(app=row["app"], version=row["version"], scope=row["scope"],
                               intent=row["intent"], revision=row["revision"],
                               active=bool(plan), channels=plan.channels if plan else (),
                               successes=row["successes"],
                               mean_ms=row["total_ms"] / row["successes"]))
        return result

    def markdown(self):
        lines = ["# 本机桌面技能"]
        for s in self.list_skills():
            steps = " → ".join(" ".join(step) for step in _TEMPLATES[s["intent"]])
            state = " → ".join(s["channels"]) if s["active"] else "已失效"
            lines.append(f'- {s["app"]} {s["version"]} · {s["intent"]} v{s["revision"]}'
                         f' · {state} · 核验通过 {s["successes"]} 次'
                         f' · 平均 {s["mean_ms"]:.1f} ms\n  - {steps}')
        return "\n".join(lines)

    def clear(self):
        with self._lock, self._db as db:
            db.execute("DELETE FROM desktop_skills")

    def close(self):
        with self._lock:
            self._db.close()
