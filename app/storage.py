import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL, asin TEXT,
    cycle INTEGER NOT NULL, created_at TEXT NOT NULL, ended_at TEXT, error TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_job ON jobs((1))
    WHERE status IN ('queued', 'running');
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES jobs(id), event TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_by_job ON events(job_id, id);
CREATE TABLE IF NOT EXISTS diagnoses (
    id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES jobs(id), asin TEXT NOT NULL,
    cycle INTEGER NOT NULL, trigger TEXT NOT NULL, created_at TEXT NOT NULL,
    reservation TEXT NOT NULL, result TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_auto_attempt ON diagnoses(asin, cycle) WHERE trigger = 'auto';
CREATE INDEX IF NOT EXISTS history_by_asin ON diagnoses(asin, cycle, id);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY, diagnosis_id INTEGER NOT NULL REFERENCES diagnoses(id),
    choice TEXT NOT NULL, note TEXT NOT NULL, saved_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recoveries (
    asin TEXT NOT NULL, cycle INTEGER NOT NULL, date TEXT NOT NULL,
    previous_cycle INTEGER NOT NULL, PRIMARY KEY(asin, cycle)
);
CREATE TABLE IF NOT EXISTS monitoring_periods (
    cycle INTEGER PRIMARY KEY, date TEXT NOT NULL, cvr REAL, total_sessions INTEGER NOT NULL,
    history_window INTEGER NOT NULL, min_history INTEGER NOT NULL, min_sessions INTEGER NOT NULL,
    source TEXT NOT NULL CHECK(source IN ('live','reconstructed'))
);
CREATE TABLE IF NOT EXISTS anomaly_episodes (
    asin TEXT NOT NULL, opened_cycle INTEGER NOT NULL REFERENCES monitoring_periods(cycle),
    opening_cvr REAL NOT NULL, reference_cvr REAL NOT NULL, reference_lcl REAL NOT NULL,
    reference_history_points INTEGER NOT NULL, reference_moving_range REAL NOT NULL,
    reference_min_sessions INTEGER NOT NULL, recovered_cycle INTEGER REFERENCES monitoring_periods(cycle),
    last_anomaly_cycle INTEGER REFERENCES monitoring_periods(cycle),
    PRIMARY KEY(asin, opened_cycle), CHECK(recovered_cycle IS NULL OR recovered_cycle > opened_cycle)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_anomaly_episode ON anomaly_episodes(asin)
    WHERE recovered_cycle IS NULL;
CREATE INDEX IF NOT EXISTS anomaly_episodes_by_recovery
    ON anomaly_episodes(recovered_cycle, opened_cycle);
"""


class Store:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
        with self.connect(write=True) as db:
            columns = {row["name"] for row in db.execute("PRAGMA table_info(anomaly_episodes)")}
            if "last_anomaly_cycle" not in columns:
                db.execute(
                    "ALTER TABLE anomaly_episodes ADD COLUMN last_anomaly_cycle INTEGER REFERENCES monitoring_periods(cycle)"
                )

    @contextmanager
    def connect(self, *, write=False):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def meta(db, key, default=None):
        row = db.execute("SELECT value FROM metadata WHERE key=?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    @staticmethod
    def set_meta(db, key, value):
        db.execute("INSERT INTO metadata VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (key, encode(value)))

    @staticmethod
    def event(db, job_id, event):
        db.execute("INSERT INTO events(job_id, event) VALUES (?, ?)", (job_id, encode(event)))

    @staticmethod
    def jobs(db, limit=12):
        rows = db.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        result = []
        for row in rows:
            job = dict(row)
            events = db.execute("SELECT event FROM events WHERE job_id=? ORDER BY id", (row["id"],))
            job["events"] = [json.loads(event["event"]) for event in events]
            result.append(job)
        return result

    @staticmethod
    def history(db, asin=None, before=None, limit=None):
        params = []
        query = """SELECT d.*, (SELECT json_object('choice', choice, 'note', note, 'saved_at', saved_at)
            FROM decisions WHERE diagnosis_id=d.id ORDER BY id DESC LIMIT 1) AS decision
            FROM diagnoses AS d WHERE result IS NOT NULL"""
        if asin is not None:
            query += " AND d.asin=?"
            params.append(asin)
        if before is not None:
            query += " AND d.cycle<?"
            params.append(before)
        query += " ORDER BY d.cycle DESC, d.id DESC"
        if limit is not None:
            query += " LIMIT ?"
            params.append(limit)
        result = []
        for row in db.execute(query, params):
            item = json.loads(row["result"])
            item.update({key: row[key] for key in ("id", "job_id", "asin", "cycle", "trigger", "created_at")})
            item["decision"] = json.loads(row["decision"]) if row["decision"] else None
            result.append(item)
        return result

    @staticmethod
    def episodes_entering(db, cycle):
        return {row["asin"]: dict(row) for row in db.execute(
            """SELECT * FROM anomaly_episodes
                WHERE opened_cycle < ? AND (recovered_cycle IS NULL OR recovered_cycle >= ?)""",
            (cycle, cycle),
        )}

    @staticmethod
    def save_period(db, cycle, report, settings, source):
        summary = report["summary"]
        db.execute(
            """INSERT INTO monitoring_periods
               (cycle,date,cvr,total_sessions,history_window,min_history,min_sessions,source)
               VALUES (?,?,?,?,?,?,?,?)""",
            (cycle, report["rows"][0]["date"], summary["cvr"], summary["total_sessions"],
             settings["history_window"], settings["min_history"], settings["min_sessions"], source),
        )
        recovered = []
        for row in report["rows"]:
            episode = row["episode"]
            if episode is None:
                continue
            if episode["opened_cycle"] == cycle:
                db.execute(
                    """INSERT INTO anomaly_episodes
                       (asin,opened_cycle,opening_cvr,reference_cvr,reference_lcl,reference_history_points,
                        reference_moving_range,reference_min_sessions,last_anomaly_cycle) VALUES (?,?,?,?,?,?,?,?,?)""",
                    (row["asin"], cycle, episode["opening_cvr"], episode["reference_cvr"],
                     episode["recovery_threshold_cvr"], row["history_points"], row["average_moving_range"],
                     settings["min_sessions"], cycle),
                )
            elif episode["recovered_cycle"] == cycle:
                stored = db.execute(
                    """UPDATE anomaly_episodes SET recovered_cycle=? WHERE asin=? AND opened_cycle=?
                       RETURNING last_anomaly_cycle""",
                    (cycle, row["asin"], episode["opened_cycle"]),
                ).fetchone()
                db.execute(
                    "INSERT INTO recoveries VALUES (?,?,?,?) ON CONFLICT(asin,cycle) DO NOTHING",
                    (row["asin"], cycle, row["date"], stored["last_anomaly_cycle"]),
                )
                recovered.append(row)
            elif row["status"] == "anomaly":
                db.execute(
                    "UPDATE anomaly_episodes SET last_anomaly_cycle=? WHERE asin=? AND opened_cycle=?",
                    (cycle, row["asin"], episode["opened_cycle"]),
                )
        return recovered

    @staticmethod
    def recoveries(db):
        rows = db.execute(
            """SELECT r.*, e.opened_cycle, r.cycle-e.opened_cycle+1 AS duration_cycles,
                      e.reference_cvr, e.reference_lcl AS recovery_threshold_cvr,
                      CASE WHEN e.opened_cycle IS NULL THEN 'legacy' ELSE p.source END AS lifecycle_source
               FROM recoveries AS r
               LEFT JOIN anomaly_episodes AS e ON e.asin=r.asin AND e.recovered_cycle=r.cycle
               LEFT JOIN monitoring_periods AS p ON p.cycle=r.cycle
               ORDER BY r.cycle DESC,r.asin"""
        )
        return [dict(row) for row in rows]

    @staticmethod
    def usage(db, cycle):
        usage = {"tool_calls": 0, "model_calls": 0, "cost_usd": 0.0, "auto_count": 0}
        for row in db.execute("SELECT trigger,result,reservation FROM diagnoses WHERE cycle=?", (cycle,)):
            spent = json.loads(row["result"])["usage"] if row["result"] else json.loads(row["reservation"])
            for key in ("tool_calls", "model_calls", "cost_usd"):
                usage[key] += spent.get(key, 0)
            usage["auto_count"] += int(row["trigger"] == "auto")
        return usage
