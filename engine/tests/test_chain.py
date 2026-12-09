import sqlite3

from dharatal.store import Store


def test_decision_log_is_hash_chained_and_tampering_shows(tmp_path):
    store = Store(str(tmp_path))
    pid = store.create_project("P", {})["id"]
    assert store.verify_log(pid) == {"ok": True, "entries": 0, "chained": 0, "broken_at": None, "decided_at": None, "head": None}
    store.decide(pid, "a" * 12, "accepted", "", "EE")
    store.decide(pid, "b" * 12, "rejected", "Not a defect", "EE")
    store.decide(pid, "a" * 12, "referred", "To the RO", "GM")
    ok = store.verify_log(pid)
    assert ok["ok"] and ok["chained"] == 3 and len(ok["head"]) == 64

    # Another project's log is its own chain.
    other = store.create_project("Q", {})["id"]
    store.decide(other, "c" * 12, "accepted", "", "EE")
    assert store.verify_log(pid)["ok"] and store.verify_log(other)["ok"]

    db = sqlite3.connect(tmp_path / "dharatal.db")
    db.execute("UPDATE decision_log SET remark='Edited later' WHERE remark='Not a defect'")
    db.commit()
    broken = store.verify_log(pid)
    assert not broken["ok"] and broken["broken_at"] == 2

    db.execute("UPDATE decision_log SET remark='Not a defect' WHERE remark='Edited later'")
    db.commit()
    assert store.verify_log(pid)["head"] == ok["head"]
    # Removing an entry from the middle breaks the chain; removing the last one changes the head,
    # which the exported register records.
    db.execute("DELETE FROM decision_log WHERE remark='Not a defect'")
    db.commit()
    assert not store.verify_log(pid)["ok"]


def test_old_log_without_chain_is_upgraded(tmp_path):
    db = sqlite3.connect(tmp_path / "dharatal.db")
    db.executescript(
        "CREATE TABLE decision_log (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, observation_id TEXT NOT NULL, "
        "status TEXT NOT NULL, remark TEXT, officer TEXT, decided_at TEXT NOT NULL);"
        "INSERT INTO decision_log (project_id, observation_id, status, remark, officer, decided_at) VALUES ('p','x','accepted','','EE','2026-01-01T00:00:00Z');"
    )
    db.commit()
    store = Store(str(tmp_path))
    store.decide("p", "y" * 12, "accepted", "", "EE")
    out = store.verify_log("p")
    assert out["ok"] and out["entries"] == 2 and out["chained"] == 1
