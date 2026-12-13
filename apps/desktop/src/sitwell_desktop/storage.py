"""Local SQLite sessions. No images, landmarks or names; no network calls.

Sync bookkeeping (schema v2) lets ``sitwell_desktop.cloud`` push an outbox; all
access stays on the GUI thread (the sync worker never touches this connection).
"""
import csv
import json
import logging
import sqlite3
import uuid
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

# SQLite expression producing a random RFC 4122 version-4 UUID (used to backfill v1 rows).
_SQL_UUID4 = ("lower(hex(randomblob(4)) || '-' || hex(randomblob(2)) || '-4' || substr(hex(randomblob(2)), 2) || '-' "
              "|| substr('89ab', 1 + (abs(random()) % 4), 1) || substr(hex(randomblob(2)), 2) || '-' || hex(randomblob(6)))")

# Version 2: cloud sync bookkeeping (see docs/desktop/sync.md).
# * sessions / alert_feedback: ``rev`` is bumped on every local change, ``synced_rev`` records the
#   revision the server acknowledged. A row is dirty while ``rev > synced_rev``; marking a pushed
#   snapshot with its own revision never hides a newer local change made during the upload.
# * events are immutable: ``synced`` is 0 until the server acknowledged them.
# * health_confirmations: ``pending`` is 1 until /reminders/{kind}/confirm answered; ``result`` keeps
#   the server outcome (accepted / duplicate / cooldown / rejected).
# * ``uuid`` columns are the client-generated ids used on the wire (idempotent uploads).
_SCHEMA_V2 = (
    "ALTER TABLE sessions ADD COLUMN uuid TEXT",
    "ALTER TABLE sessions ADD COLUMN rev INTEGER NOT NULL DEFAULT 1",
    "ALTER TABLE sessions ADD COLUMN synced_rev INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE events ADD COLUMN uuid TEXT",
    "ALTER TABLE events ADD COLUMN synced INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE alert_feedback ADD COLUMN rev INTEGER NOT NULL DEFAULT 1",
    "ALTER TABLE alert_feedback ADD COLUMN synced_rev INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE health_confirmations ADD COLUMN uuid TEXT",
    "ALTER TABLE health_confirmations ADD COLUMN pending INTEGER NOT NULL DEFAULT 1",
    "ALTER TABLE health_confirmations ADD COLUMN result TEXT",
    f"UPDATE sessions SET uuid={_SQL_UUID4} WHERE uuid IS NULL",
    f"UPDATE events SET uuid={_SQL_UUID4} WHERE uuid IS NULL",
    f"UPDATE health_confirmations SET uuid={_SQL_UUID4} WHERE uuid IS NULL",
    "CREATE UNIQUE INDEX IF NOT EXISTS sessions_uuid ON sessions(uuid)",
    "CREATE UNIQUE INDEX IF NOT EXISTS events_uuid ON events(uuid)",
    "CREATE UNIQUE INDEX IF NOT EXISTS health_confirmations_uuid ON health_confirmations(uuid)",
    "CREATE INDEX IF NOT EXISTS events_session ON events(session_id)",
)

#: Session sources uploaded to the cloud. Video-file sessions are local tests and stay local.
CLOUD_SOURCES = ("camera", "demo")
_CLOUD_SOURCES_SQL = "('camera','demo')"

# MIGRATIONS[n] upgrades a database from version n-1 to n. Append new steps and
# bump SCHEMA_VERSION; never edit old ones.
MIGRATIONS: dict[int, tuple[str, ...]] = {1: _SCHEMA_V1, 2: _SCHEMA_V2}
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
    if db.in_transaction:
        db.commit()
    for step in range(version + 1, target + 1):
        # Explicit transaction: DDL (ALTER TABLE) is not covered by sqlite3's implicit
        # transactions, and a half-applied step must not be left behind.
        db.execute("BEGIN")
        try:
            for statement in MIGRATIONS[step]:
                db.execute(statement)
            db.execute(f"PRAGMA user_version={step:d}")
            db.commit()
        except BaseException:
            db.rollback()
            raise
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
        self.db.execute("UPDATE sessions SET ended_at='interrupted', rev=rev+1 WHERE ended_at IS NULL")
        self.db.commit()
        self.closed = False

    def start(self, source: str, mode: str) -> int:
        cur = self.db.execute("INSERT INTO sessions(started_at,source,mode,uuid) VALUES (?,?,?,?)",
                              (utc_now(), source, mode, str(uuid.uuid4())))
        self.db.commit()
        return cur.lastrowid

    def checkpoint(self, session_id: int, engine, finish: bool = False):
        self.db.execute(
            "UPDATE sessions SET valid_seconds=?,deviation_seconds=?,alerts=?,rev=rev+1 WHERE id=?",
            (engine.valid_seconds, engine.deviation_seconds, engine.alert_count, session_id),
        )
        if finish:
            self.db.execute("UPDATE sessions SET ended_at=? WHERE id=?", (utc_now(), session_id))
        self.db.commit()

    def event(self, session_id: int, kind: str, detail: str, elapsed: float):
        cur = self.db.execute(
            "INSERT INTO events(session_id,created_at,kind,detail,elapsed_seconds,uuid) VALUES (?,?,?,?,?,?)",
            (session_id, utc_now(), kind, detail, elapsed, str(uuid.uuid4())))
        self.db.commit()
        return cur.lastrowid

    def review_alert(self, event_id, verdict):
        if verdict not in ("useful", "false_alarm"):
            raise ValueError("Unknown feedback")
        row = self.db.execute("SELECT id FROM events WHERE id=? AND kind='alert'", (event_id,)).fetchone()
        if row is None:
            raise ValueError("Alert no longer exists")
        self.db.execute(
            "INSERT INTO alert_feedback(alert_event_id,verdict,updated_at) VALUES (?,?,?) "
            "ON CONFLICT(alert_event_id) DO UPDATE SET verdict=excluded.verdict, updated_at=excluded.updated_at, "
            "rev=alert_feedback.rev+1", (event_id, verdict, utc_now()))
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

    def confirm_health(self, kind, source, was_due, preferences) -> str:
        """Record a confirmation (pending upload) and the reminder preferences; returns its UUID."""
        key = str(uuid.uuid4())
        with self.db:
            self.db.execute(
                "INSERT INTO health_confirmations(created_at,kind,source,was_due,uuid) VALUES (?,?,?,?,?)",
                (utc_now(), kind, source, int(was_due), key))
            self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES ('wellbeing',?)",
                            (json.dumps(preferences),))
        return key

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

    # -- cloud sync bookkeeping (GUI thread) -------------------------------------------
    def session_uuid(self, session_id: int | None) -> str | None:
        if session_id is None:
            return None
        row = self.db.execute("SELECT uuid FROM sessions WHERE id=?", (session_id,)).fetchone()
        return row["uuid"] if row else None

    def outbox(self, max_sessions: int = 200, max_events: int = 1000, max_feedback: int = 1000):
        """Unsynced cloud rows as ``(sessions, events, feedback)`` lists of sqlite rows.

        Events are only returned when their session is already synced or part of this
        batch; feedback only when its event is (the server rejects dangling references).
        """
        sessions = self.db.execute(
            f"SELECT * FROM sessions WHERE rev>synced_rev AND source IN {_CLOUD_SOURCES_SQL} "
            "ORDER BY id LIMIT ?", (max_sessions,)).fetchall()
        in_batch = {row["id"] for row in sessions}
        events = [row for row in self.db.execute(
            "SELECT e.*, s.uuid AS session_uuid, s.synced_rev AS session_synced FROM events e "
            f"JOIN sessions s ON s.id=e.session_id WHERE e.synced=0 AND s.source IN {_CLOUD_SOURCES_SQL} "
            "ORDER BY e.id").fetchall()
            if row["session_synced"] > 0 or row["session_id"] in in_batch][:max_events]
        events_in_batch = {row["id"] for row in events}
        feedback = [row for row in self.db.execute(
            "SELECT f.*, e.uuid AS event_uuid, e.synced AS event_synced FROM alert_feedback f "
            "JOIN events e ON e.id=f.alert_event_id JOIN sessions s ON s.id=e.session_id "
            f"WHERE f.rev>f.synced_rev AND s.source IN {_CLOUD_SOURCES_SQL} ORDER BY f.alert_event_id").fetchall()
            if row["event_synced"] or row["alert_event_id"] in events_in_batch][:max_feedback]
        return sessions, events, feedback

    def mark_synced(self, sessions=(), events=(), feedback=()) -> None:
        """Record acknowledged uploads: ``sessions``/``feedback`` as (id, rev) pairs, ``events`` as ids."""
        with self.db:
            self.db.executemany("UPDATE sessions SET synced_rev=MAX(synced_rev, ?) WHERE id=?",
                                [(rev, row_id) for row_id, rev in sessions])
            self.db.executemany("UPDATE events SET synced=1 WHERE id=?", [(row_id,) for row_id in events])
            self.db.executemany("UPDATE alert_feedback SET synced_rev=MAX(synced_rev, ?) WHERE alert_event_id=?",
                                [(rev, row_id) for row_id, rev in feedback])

    def reset_sync_marks(self) -> None:
        """Mark every cloud row as not uploaded (the server lost data we thought it had)."""
        with self.db:
            self.db.execute("UPDATE sessions SET synced_rev=0")
            self.db.execute("UPDATE events SET synced=0")
            self.db.execute("UPDATE alert_feedback SET synced_rev=0")

    def pending_confirmations(self, limit: int = 50):
        return self.db.execute(
            "SELECT id,uuid,created_at,kind,source FROM health_confirmations WHERE pending=1 ORDER BY id LIMIT ?",
            (limit,)).fetchall()

    def resolve_confirmation(self, row_id: int, result: str) -> None:
        self.db.execute("UPDATE health_confirmations SET pending=0, result=? WHERE id=?", (result, row_id))
        self.db.commit()

    def pending_confirmation_counts(self, day: str) -> dict[str, int]:
        """Pending (not yet acknowledged) confirmations per kind on a local calendar day."""
        start = datetime.fromisoformat(day)
        bounds = tuple(bound.astimezone(UTC).isoformat(timespec="seconds")
                       for bound in (start, start + timedelta(days=1)))
        rows = self.db.execute(
            "SELECT kind, COUNT(*) AS n FROM health_confirmations WHERE pending=1 AND created_at>=? AND created_at<? "
            "GROUP BY kind", bounds).fetchall()
        return {row["kind"]: row["n"] for row in rows}

    def pending_sync_count(self) -> int:
        """Rows waiting for upload (sessions, events, feedback, confirmations)."""
        return self.db.execute(
            f"SELECT (SELECT COUNT(*) FROM sessions WHERE rev>synced_rev AND source IN {_CLOUD_SOURCES_SQL})"
            " + (SELECT COUNT(*) FROM events e JOIN sessions s ON s.id=e.session_id"
            f"    WHERE e.synced=0 AND s.source IN {_CLOUD_SOURCES_SQL})"
            " + (SELECT COUNT(*) FROM alert_feedback f JOIN events e ON e.id=f.alert_event_id"
            "    JOIN sessions s ON s.id=e.session_id"
            f"    WHERE f.rev>f.synced_rev AND s.source IN {_CLOUD_SOURCES_SQL})"
            " + (SELECT COUNT(*) FROM health_confirmations WHERE pending=1)").fetchone()[0]

    def close(self):
        if not self.closed:
            self.closed = True
            self.db.close()
