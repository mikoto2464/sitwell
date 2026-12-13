"""Local SQLite sessions. No images, landmarks, names, or cloud calls."""
import csv
import json
import logging
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# Version 1 is the layout shipped up to v0.20 (created without a user_version).
# Existing user databases report user_version 0 and already contain these tables;
# ``CREATE ... IF NOT EXISTS`` keeps the step idempotent for them.
_SCHEMA_V1 = (
    """CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT,
        source TEXT NOT NULL, mode TEXT NOT NULL, valid_seconds REAL DEFAULT 0,
        deviation_seconds REAL DEFAULT 0, alerts INTEGER DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL,
        created_at TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL,
        elapsed_seconds REAL NOT NULL)""",
    "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS alert_feedback (
        alert_event_id INTEGER PRIMARY KEY, verdict TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS health_confirmations (
        id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, kind TEXT NOT NULL,
        source TEXT NOT NULL, was_due INTEGER NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS health_confirmations_date ON health_confirmations(created_at)",
)

# MIGRATIONS[n] upgrades a database from version n-1 to n. Append new steps
# (e.g. sync columns / an outbox table) and bump SCHEMA_VERSION; never edit old ones.
MIGRATIONS: dict[int, tuple[str, ...]] = {1: _SCHEMA_V1}
SCHEMA_VERSION = max(MIGRATIONS)


def schema_version(db: sqlite3.Connection) -> int:
    return db.execute("PRAGMA user_version").fetchone()[0]


def migrate(db: sqlite3.Connection, target: int = SCHEMA_VERSION) -> int:
    """Apply pending migrations, one transaction per version. Returns the new version.

    A database written by a newer release is left untouched (migrations are additive).
    """
    version = schema_version(db)
    if version > target:
        logging.warning("Database schema %s is newer than supported %s", version, target)
        return version
    for step in range(version + 1, target + 1):
        with db:
            for statement in MIGRATIONS[step]:
                db.execute(statement)
            db.execute(f"PRAGMA user_version={step:d}")
    return schema_version(db)


class Store:
    """GUI-thread SQLite access for sessions, events, feedback, health and settings."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        migrate(self.db)
        # A process can be killed; unclosed rows remain explicitly interrupted.
        self.db.execute("UPDATE sessions SET ended_at='interrupted' WHERE ended_at IS NULL")
        self.db.commit()
        self.closed = False

    def start(self, source: str, mode: str) -> int:
        cur = self.db.execute("INSERT INTO sessions(started_at,source,mode) VALUES (?,?,?)", (utc_now(), source, mode))
        self.db.commit()
        return cur.lastrowid

    def checkpoint(self, session_id: int, engine, finish: bool = False):
        self.db.execute(
            "UPDATE sessions SET valid_seconds=?,deviation_seconds=?,alerts=? WHERE id=?",
            (engine.valid_seconds, engine.deviation_seconds, engine.alert_count, session_id),
        )
        if finish:
            self.db.execute("UPDATE sessions SET ended_at=? WHERE id=?", (utc_now(), session_id))
        self.db.commit()

    def event(self, session_id: int, kind: str, detail: str, elapsed: float):
        cur = self.db.execute("INSERT INTO events(session_id,created_at,kind,detail,elapsed_seconds) VALUES (?,?,?,?,?)",
                        (session_id, utc_now(), kind, detail, elapsed))
        self.db.commit()
        return cur.lastrowid

    def review_alert(self, event_id, verdict):
        if verdict not in ("useful", "false_alarm"):
            raise ValueError("Unknown feedback")
        row = self.db.execute("SELECT id FROM events WHERE id=? AND kind='alert'", (event_id,)).fetchone()
        if row is None:
            raise ValueError("Alert no longer exists")
        self.db.execute("INSERT OR REPLACE INTO alert_feedback VALUES (?,?,?)", (event_id, verdict, utc_now()))
        self.db.commit()

    def alert_reviews(self, source=None):
        query = """SELECT e.id,e.created_at,e.detail,e.session_id,s.source,f.verdict
            FROM events e JOIN sessions s ON s.id=e.session_id
            LEFT JOIN alert_feedback f ON f.alert_event_id=e.id WHERE e.kind='alert'"""
        if source:
            query += " AND s.source=?"
        return self.db.execute(query+" ORDER BY e.id DESC LIMIT 100", (source,) if source else ()).fetchall()

    def sessions(self, source: str | None = None):
        if source:
            return self.db.execute("SELECT * FROM sessions WHERE source=? ORDER BY id DESC LIMIT 100", (source,)).fetchall()
        return self.db.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 100").fetchall()

    def events(self, session_id: int):
        return self.db.execute("SELECT * FROM events WHERE session_id=? ORDER BY id DESC LIMIT 100", (session_id,)).fetchall()

    def today_camera_summary(self, active_id, engine):
        # Sessions belong to their local start date, like the history view.
        midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
        lower = midnight.isoformat(timespec="seconds")
        rows = self.db.execute(
            "SELECT id, valid_seconds, deviation_seconds, alerts FROM sessions WHERE source='camera' AND started_at>=?",
            (lower,),
        ).fetchall()
        valid = deviation = 0.
        alerts = 0
        for row in rows:
            if row["id"] == active_id:
                valid += engine.valid_seconds
                deviation += engine.deviation_seconds
                alerts += engine.alert_count
            else:
                valid += row["valid_seconds"] or 0
                deviation += row["deviation_seconds"] or 0
                alerts += row["alerts"] or 0
        return dict(sessions=len(rows), valid_seconds=int(valid), deviation_seconds=int(deviation), alerts=alerts)

    def save_settings(self, values: dict):
        for key, value in values.items():
            self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)", (key, json.dumps(value)))
        self.db.commit()

    def confirm_health(self, kind, source, was_due, preferences):
        with self.db:
            self.db.execute(
                "INSERT INTO health_confirmations(created_at,kind,source,was_due) VALUES (?,?,?,?)",
                (utc_now(), kind, source, int(was_due)))
            self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES ('wellbeing',?)",
                            (json.dumps(preferences),))

    def review_events(self, day):
        # The DB stores UTC; a review uses the host's local calendar day.
        start = datetime.fromisoformat(day)
        bounds = tuple(bound.astimezone(UTC).isoformat(timespec="seconds")
                       for bound in (start, start + timedelta(days=1)))
        health = self.db.execute(
            "SELECT created_at,kind,source,was_due FROM health_confirmations "
            "WHERE created_at>=? AND created_at<? ORDER BY created_at", bounds).fetchall()
        alerts = self.db.execute(
            "SELECT e.created_at,e.detail FROM events e JOIN sessions s ON s.id=e.session_id "
            "LEFT JOIN alert_feedback f ON f.alert_event_id=e.id "
            "WHERE s.source='camera' AND e.kind='alert' AND e.created_at>=? AND e.created_at<? "
            "AND (f.verdict IS NULL OR f.verdict!='false_alarm')", bounds).fetchall()
        return health, alerts

    def load_settings(self) -> dict:
        return {row["key"]: json.loads(row["value"]) for row in self.db.execute("SELECT * FROM settings")}

    def export(self, path: Path, source: str | None = None):
        # Explicit source column remains present even in a filtered export.
        query = "SELECT * FROM sessions" + (" WHERE source=?" if source else "") + " ORDER BY id"
        rows = self.db.execute(query, (source,) if source else ()).fetchall()
        headers = [r[1] for r in self.db.execute("PRAGMA table_info(sessions)")]
        with open(path, "w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            writer.writerows(tuple(row) for row in rows)
        return len(rows)

    def clear_history(self):
        self.db.execute("DELETE FROM alert_feedback")
        self.db.execute("DELETE FROM events")
        self.db.execute("DELETE FROM sessions")
        self.db.execute("DELETE FROM health_confirmations")
        self.db.execute("DELETE FROM settings WHERE key='daily_review'")
        self.db.commit()

    def close(self):
        if not self.closed:
            self.closed = True
            self.db.close()
