"""SQLite store: projects, reviews (one per submission revision), officer decisions and their log."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, particulars TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, revision INTEGER NOT NULL, label TEXT,
    folder TEXT NOT NULL, status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0, message TEXT,
    result TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    project_id TEXT NOT NULL, observation_id TEXT NOT NULL, status TEXT NOT NULL,
    remark TEXT, officer TEXT, decided_at TEXT NOT NULL,
    PRIMARY KEY (project_id, observation_id)
);
CREATE TABLE IF NOT EXISTS decision_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, observation_id TEXT NOT NULL,
    status TEXT NOT NULL, remark TEXT, officer TEXT, decided_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS replies (
    project_id TEXT NOT NULL, review_id TEXT NOT NULL, observation_id TEXT NOT NULL,
    position TEXT, reply TEXT, received_at TEXT NOT NULL,
    PRIMARY KEY (project_id, review_id, observation_id)
);
CREATE TABLE IF NOT EXISTS wordings (
    project_id TEXT NOT NULL, observation_id TEXT NOT NULL, text TEXT NOT NULL, saved_at TEXT NOT NULL,
    PRIMARY KEY (project_id, observation_id)
);
CREATE TABLE IF NOT EXISTS translations (
    key TEXT PRIMARY KEY, lang TEXT NOT NULL, source TEXT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL
);
"""

DECISIONS = {"pending_review", "accepted", "rejected", "referred"}
GENESIS = "0" * 64
LOG_FIELDS = ("project_id", "observation_id", "status", "remark", "officer", "decided_at")


def chain_hash(prev: str, entry: dict[str, Any]) -> str:
    body = json.dumps({k: entry.get(k) or "" for k in LOG_FIELDS}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(f"{prev}|{body}".encode("utf-8")).hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    def __init__(self, data_dir: str) -> None:
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(os.path.join(data_dir, "dharatal.db"), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.executescript(SCHEMA)
            cols = {r[1] for r in self._db.execute("PRAGMA table_info(decision_log)")}
            if "hash" not in cols:
                self._db.execute("ALTER TABLE decision_log ADD COLUMN prev_hash TEXT")
                self._db.execute("ALTER TABLE decision_log ADD COLUMN hash TEXT")
            self._db.commit()
            # A review that was running when the server stopped cannot finish.
            self._db.execute("UPDATE reviews SET status='failed', message='Interrupted by a restart' WHERE status='running'")
            self._db.commit()

    def _run(self, sql: str, args: tuple = ()) -> None:
        with self._lock:
            self._db.execute(sql, args)
            self._db.commit()

    def _all(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    # ---- projects ----
    def create_project(self, name: str, particulars: dict[str, Any]) -> dict[str, Any]:
        pid = uuid.uuid4().hex[:10]
        self._run("INSERT INTO projects VALUES (?,?,?,?)", (pid, name, json.dumps(particulars), now()))
        return self.project(pid)

    def project(self, pid: str) -> dict[str, Any] | None:
        rows = self._all("SELECT * FROM projects WHERE id=?", (pid,))
        if not rows:
            return None
        p = dict(rows[0])
        p["particulars"] = json.loads(p["particulars"])
        p["reviews"] = self.reviews(pid)
        return p

    def projects(self) -> list[dict[str, Any]]:
        return [self.project(r["id"]) for r in self._all("SELECT id FROM projects ORDER BY created_at DESC")]

    def delete_project(self, pid: str) -> None:
        for table in ("decision_log", "decisions", "replies", "wordings", "reviews"):
            self._run(f"DELETE FROM {table} WHERE project_id=?", (pid,))
        self._run("DELETE FROM projects WHERE id=?", (pid,))

    # ---- reviews ----
    def create_review(self, pid: str, label: str | None = None) -> dict[str, Any]:
        rows = self._all("SELECT COALESCE(MAX(revision), 0) AS n FROM reviews WHERE project_id=?", (pid,))
        revision = rows[0]["n"] + 1
        rid = uuid.uuid4().hex[:10]
        folder = os.path.join(self.data_dir, "submissions", pid, f"R{revision}")
        os.makedirs(folder, exist_ok=True)
        self._run(
            "INSERT INTO reviews (id, project_id, revision, label, folder, status, progress, message, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (rid, pid, revision, label or f"Revision R{revision}", folder, "uploaded", 0.0, "Waiting", now()),
        )
        return self.review(rid, with_result=False)

    def set_progress(self, rid: str, status: str, progress: float, message: str) -> None:
        self._run("UPDATE reviews SET status=?, progress=?, message=? WHERE id=?", (status, progress, message, rid))

    def set_result(self, rid: str, result: dict[str, Any]) -> None:
        self._run(
            "UPDATE reviews SET status='done', progress=1, message='Done', result=? WHERE id=?",
            (json.dumps(result), rid),
        )

    def review(self, rid: str, with_result: bool = True) -> dict[str, Any] | None:
        rows = self._all("SELECT * FROM reviews WHERE id=?", (rid,))
        if not rows:
            return None
        r = dict(rows[0])
        raw = r.pop("result")
        if with_result and raw:
            result = json.loads(raw)
            decisions = self.decisions(r["project_id"])
            replies = self.latest_replies(r["project_id"], r["revision"])
            wordings = self.wordings(r["project_id"])
            for o in result["observations"]:
                if o["id"] in wordings:
                    o["wording"] = wordings[o["id"]]
                d = decisions.get(o["id"])
                if d:
                    o["status"], o["remark"], o["officer"], o["decided_at"] = d["status"], d["remark"], d["officer"], d["decided_at"]
                if o["id"] in replies:
                    o["reply"] = replies[o["id"]]
            r["result"] = result
        elif raw:
            summary = json.loads(raw)["summary"]
            r["summary"] = summary
        return r

    def reviews(self, pid: str) -> list[dict[str, Any]]:
        rows = self._all("SELECT id FROM reviews WHERE project_id=? ORDER BY revision", (pid,))
        return [self.review(r["id"], with_result=False) for r in rows]

    # ---- decisions ----
    def decide(self, pid: str, observation_id: str, status: str, remark: str, officer: str) -> dict[str, Any]:
        if status not in DECISIONS:
            raise ValueError(f"Unknown decision: {status}")
        at = now()
        self._run(
            "INSERT INTO decisions VALUES (?,?,?,?,?,?) ON CONFLICT(project_id, observation_id) "
            "DO UPDATE SET status=excluded.status, remark=excluded.remark, officer=excluded.officer, decided_at=excluded.decided_at",
            (pid, observation_id, status, remark, officer, at),
        )
        self._append_log(pid, observation_id, status, remark, officer, at)
        return {"observation_id": observation_id, "status": status, "remark": remark, "officer": officer, "decided_at": at}

    def _append_log(self, pid: str, observation_id: str, status: str, remark: str, officer: str, at: str) -> str:
        with self._lock:
            # Each entry carries the hash of the one before it in the project's log, so that an entry changed or
            # removed afterwards breaks the chain (see ``verify_log``).
            last = self._db.execute(
                "SELECT hash FROM decision_log WHERE project_id=? AND hash IS NOT NULL ORDER BY id DESC LIMIT 1", (pid,)
            ).fetchone()
            prev = last["hash"] if last else GENESIS
            entry = {"project_id": pid, "observation_id": observation_id, "status": status, "remark": remark,
                     "officer": officer, "decided_at": at}
            head = chain_hash(prev, entry)
            self._db.execute(
                "INSERT INTO decision_log (project_id, observation_id, status, remark, officer, decided_at, prev_hash, hash) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (pid, observation_id, status, remark, officer, at, prev, head),
            )
            self._db.commit()
        return head

    def issued(self, pid: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self._all("SELECT * FROM decision_log WHERE project_id=? AND status='issued' ORDER BY id", (pid,))]

    def record_issue(self, pid: str, revision: int, number: str, digest: str, officer: str) -> dict[str, Any]:
        """Enter an issued letter in the hash-chained log: its number and the SHA-256 of the file as sent."""
        at = now()
        remark = f"Letter {number}, SHA-256 {digest}"
        head = self._append_log(pid, f"letter R{revision}", "issued", remark, officer, at)
        return {"number": number, "sha256": digest, "issued_at": at, "officer": officer, "chain_head": head}

    # ---- wording kept for the letter ----
    def save_wording(self, pid: str, observation_id: str, text: str | None) -> None:
        """Keep ``text`` as the observation's wording in the letter; empty text removes it."""
        if text and text.strip():
            self._run(
                "INSERT INTO wordings VALUES (?,?,?,?) ON CONFLICT(project_id, observation_id) "
                "DO UPDATE SET text=excluded.text, saved_at=excluded.saved_at",
                (pid, observation_id, text.strip(), now()),
            )
        else:
            self._run("DELETE FROM wordings WHERE project_id=? AND observation_id=?", (pid, observation_id))

    def wordings(self, pid: str) -> dict[str, str]:
        return {r["observation_id"]: r["text"] for r in self._all("SELECT observation_id, text FROM wordings WHERE project_id=?", (pid,))}

    def decisions(self, pid: str) -> dict[str, dict[str, Any]]:
        return {r["observation_id"]: dict(r) for r in self._all("SELECT * FROM decisions WHERE project_id=?", (pid,))}

    def decision_log(self, pid: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self._all("SELECT * FROM decision_log WHERE project_id=? ORDER BY id DESC", (pid,))]

    # ---- translations (cache of accepted machine translations) ----
    def get_translation(self, key: str) -> str | None:
        rows = self._all("SELECT text FROM translations WHERE key=?", (key,))
        return rows[0]["text"] if rows else None

    def put_translation(self, key: str, lang: str, source: str, text: str) -> None:
        self._run("INSERT OR REPLACE INTO translations VALUES (?,?,?,?,?)", (key, lang, source, text, now()))

    # ---- officer feedback ----
    def check_feedback(self, recent: int = 5) -> dict[str, Any]:
        """How officers decided the findings of each check, across every project.

        A rejection is an officer saying the finding does not hold, so the share of
        accepted findings among accepted and rejected ones is the check's precision as
        the officers see it. Recent rejection remarks show what to change in the check.
        """
        checks: dict[str, dict[str, Any]] = {}
        for p in self._all("SELECT id, name FROM projects"):
            decisions = self.decisions(p["id"])
            if not decisions:
                continue
            seen: dict[str, dict[str, Any]] = {}
            for r in self._all("SELECT result FROM reviews WHERE project_id=? AND result IS NOT NULL ORDER BY revision", (p["id"],)):
                for o in json.loads(r["result"])["observations"]:
                    seen[o["id"]] = o
            for oid, d in decisions.items():
                o = seen.get(oid)
                if o is None or d["status"] == "pending_review":
                    continue
                c = checks.setdefault(o["check_id"], {"check_id": o["check_id"], "category": o["category"], "accepted": 0,
                                                       "rejected": 0, "referred": 0, "projects": set(), "rejections": []})
                c[d["status"]] += 1
                c["projects"].add(p["id"])
                if d["status"] == "rejected":
                    c["rejections"].append({"project": p["name"], "title": o["title"], "remark": d["remark"],
                                            "officer": d["officer"], "decided_at": d["decided_at"]})
        out = []
        for c in checks.values():
            judged = c["accepted"] + c["rejected"]
            precision = c["accepted"] / judged if judged else None
            c["rejections"].sort(key=lambda x: x["decided_at"], reverse=True)
            out.append({
                **{k: c[k] for k in ("check_id", "category", "accepted", "rejected", "referred")},
                "decided": judged + c["referred"],
                "projects": len(c["projects"]),
                "precision": None if precision is None else round(precision, 3),
                "needs_attention": precision is not None and judged >= 3 and precision < 0.5,
                "recent_rejections": c["rejections"][:recent],
            })
        out.sort(key=lambda c: (c["precision"] if c["precision"] is not None else 2, -c["decided"]))
        accepted = sum(c["accepted"] for c in out)
        rejected = sum(c["rejected"] for c in out)
        return {
            "checks": out,
            "accepted": accepted,
            "rejected": rejected,
            "referred": sum(c["referred"] for c in out),
            "precision": round(accepted / (accepted + rejected), 3) if accepted + rejected else None,
        }

    # ---- consultant replies ----
    def save_replies(self, pid: str, rid: str, replies: list[dict[str, Any]]) -> int:
        at = now()
        with self._lock:
            self._db.execute("DELETE FROM replies WHERE review_id=?", (rid,))
            self._db.executemany(
                "INSERT OR REPLACE INTO replies VALUES (?,?,?,?,?,?)",
                [(pid, rid, r["observation_id"], r["position"], r["reply"], at) for r in replies],
            )
            self._db.commit()
        return len(replies)

    def replies(self, rid: str) -> dict[str, dict[str, Any]]:
        return {r["observation_id"]: dict(r) for r in self._all("SELECT * FROM replies WHERE review_id=?", (rid,))}

    def latest_replies(self, pid: str, up_to_revision: int) -> dict[str, dict[str, Any]]:
        """The latest reply to each observation, given to this review or an earlier one of the project."""
        rows = self._all(
            "SELECT p.*, r.revision FROM replies p JOIN reviews r ON r.id = p.review_id "
            "WHERE p.project_id=? AND r.revision <= ? ORDER BY r.revision",
            (pid, up_to_revision),
        )
        return {row["observation_id"]: {"position": row["position"], "reply": row["reply"], "to_revision": row["revision"],
                                        "received_at": row["received_at"]} for row in rows}

    def verify_log(self, pid: str) -> dict[str, Any]:
        """Recompute the hash chain of a project's decision log. Any edited, inserted or deleted entry breaks it."""
        rows = self._all("SELECT * FROM decision_log WHERE project_id=? ORDER BY id", (pid,))
        prev = GENESIS
        chained = 0
        for n, r in enumerate(rows, start=1):
            if r["hash"] is None:  # entries written before the chain existed
                continue
            if r["prev_hash"] != prev or chain_hash(prev, dict(r)) != r["hash"]:
                return {"ok": False, "entries": len(rows), "chained": chained, "broken_at": n, "decided_at": r["decided_at"],
                        "head": None}
            prev = r["hash"]
            chained += 1
        return {"ok": True, "entries": len(rows), "chained": chained, "broken_at": None, "decided_at": None,
                "head": prev if chained else None}
