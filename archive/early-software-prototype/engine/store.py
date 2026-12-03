"""Local SQLite storage. Works with no internet connection."""
import json
import os
import sqlite3
import threading

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (ts TEXT, kw REAL, kva REAL, pf REAL, amps REAL);
CREATE TABLE IF NOT EXISTS batches (id INTEGER PRIMARY KEY, start TEXT, end TEXT, kwh REAL,
    cost REAL, hold_minutes REAL, extra_hold_cost REAL, kwh_per_tonne REAL, data TEXT);
CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY, batch_id INTEGER, raised_at TEXT,
    status TEXT, responded_at TEXT, escalated INTEGER, est_saving REAL);
CREATE TABLE IF NOT EXISTS events (ts TEXT, text TEXT);
"""


class Store:
    def __init__(self, path: str = ":memory:", keep_readings_every: int = 5):
        if path != ":memory:":
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.path = path
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.every = keep_readings_every       # store one raw reading in N
        self._n = 0
        self.db.executescript(SCHEMA)

    def clear(self) -> None:
        with self.lock:
            for t in ("readings", "batches", "alerts", "events"):
                self.db.execute(f"DELETE FROM {t}")
            self.db.commit()

    def add_reading(self, ts: str, r: dict) -> None:
        self._n += 1
        if self._n % self.every:
            return
        with self.lock:
            self.db.execute("INSERT INTO readings VALUES (?,?,?,?,?)",
                            (ts, r["kw"], r.get("kva"), r.get("pf"), r.get("amps")))

    def save_batch(self, b: dict) -> None:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO batches VALUES (?,?,?,?,?,?,?,?,?)",
                            (b["id"], b["start"], b["end"], b["kwh"], b["cost"], b["hold_minutes"],
                             b["extra_hold_cost"], b["kwh_per_tonne"], json.dumps(b)))

    def save_alert(self, a: dict) -> None:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO alerts VALUES (?,?,?,?,?,?,?)",
                            (a["id"], a["batch_id"], a["raised_at"], a["status"], a["responded_at"],
                             int(a["escalated"]), a["est_saving"]))

    def save_event(self, ts: str, text: str) -> None:
        with self.lock:
            self.db.execute("INSERT INTO events VALUES (?,?)", (ts, text))

    def commit(self) -> None:
        with self.lock:
            self.db.commit()

    def batches(self) -> list:
        with self.lock:
            rows = self.db.execute("SELECT data FROM batches ORDER BY id").fetchall()
        return [json.loads(r[0]) for r in rows]
