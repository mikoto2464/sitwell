"""Qt-free settings migration, health reminder model, review lookup and DB schema versioning."""
import sqlite3

import pytest

from sitwell_desktop.review import runner
from sitwell_desktop.settings import SENSITIVITY_LEVELS, load_settings, sensitivity_index, set_sensitivity
from sitwell_desktop.storage import SCHEMA_VERSION, Store, migrate, schema_version
from sitwell_desktop.wellbeing import CONFIRM_COOLDOWN_SECONDS, HealthReminders


def test_settings_migrate_old_policies_and_snap_to_tiers():
    s = load_settings({"policy_version": 1, "hold_seconds": 15, "sensitivity": "sensitive", "mode": "reading",
                       "tracking_method": "bogus", "cooldown_seconds": "x"})
    assert s.hold_seconds == 5 and s.sensitivity == "high" and s.sensitivity_percent == 76
    assert s.mode == "unified" and s.tracking_method == "landmarks" and s.cooldown_seconds == 60
    s = load_settings({"policy_version": 8, "sensitivity_percent": 40, "hold_seconds": 500})
    assert (s.sensitivity_percent, s.sensitivity, s.hold_seconds) == (34, "standard", 90)
    set_sensitivity(s, 0)
    assert (s.sensitivity_percent, s.sensitivity, sensitivity_index(s)) == (16, "relaxed", 0)
    assert [level.percent for level in SENSITIVITY_LEVELS] == [16, 34, 53, 76]


def test_health_confirmation_rolls_back_when_persisting_fails_and_keeps_unknown_keys():
    model = HealthReminders({"day": "2026-12-13", "water_count": 2, "task": "keep"}, 0, 1000, "2026-12-13")
    assert model.count("water") == 2

    def fail(*_):
        raise sqlite3.OperationalError("locked")
    with pytest.raises(sqlite3.OperationalError):
        model.confirm("water", 10, 1010, fail)
    assert model.count("water") == 2 and "water" not in model.confirmation_expiry
    stored = []
    assert model.confirm("water", 10, 1010, lambda due, prefs: stored.append((due, dict(prefs))))
    assert stored[0][1]["water_count"] == 3 and stored[0][1]["task"] == "keep"
    assert not model.confirm("water", 11, 1011, lambda *_: None)  # Cooldown.
    restored = HealthReminders(model.preferences(), 0, 1010 + 100, "2026-12-13")
    assert restored.reminder("water").confirmation_remaining(0) == CONFIRM_COOLDOWN_SECONDS - 100
    assert model.roll_day("2026-12-14") and model.count("water") == 0


def test_review_runtime_name_is_platform_specific(monkeypatch, tmp_path):
    monkeypatch.setattr(runner.os, "name", "nt")
    assert runner.review_paths(tmp_path)[0].name == "llama-completion.exe"
    monkeypatch.setattr(runner.os, "name", "posix")
    assert runner.review_paths(tmp_path) == (tmp_path / "llama-completion", tmp_path / runner.MODEL_NAME)


LEGACY_SCHEMA = """
CREATE TABLE sessions (id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT, source TEXT NOT NULL,
    mode TEXT NOT NULL, valid_seconds REAL DEFAULT 0, deviation_seconds REAL DEFAULT 0, alerts INTEGER DEFAULT 0);
CREATE TABLE events (id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL, created_at TEXT NOT NULL,
    kind TEXT NOT NULL, detail TEXT NOT NULL, elapsed_seconds REAL NOT NULL);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO sessions(started_at, ended_at, source, mode) VALUES ('2026-01-01T00:00:00+00:00', 'x', 'camera', 'screen');
INSERT INTO settings VALUES ('hold_seconds', '8');
"""


def test_existing_unversioned_database_is_migrated_without_data_loss(tmp_path):
    path = tmp_path / "old.sqlite3"
    db = sqlite3.connect(path)
    db.executescript(LEGACY_SCHEMA)
    db.close()
    store = Store(path)
    assert schema_version(store.db) == SCHEMA_VERSION == 1
    assert len(store.sessions()) == 1 and store.load_settings()["hold_seconds"] == 8
    assert store.alert_reviews() == []  # Tables added by later releases now exist.
    store.close()
    store.close()  # Idempotent.


def test_newer_schema_is_left_untouched(tmp_path):
    db = sqlite3.connect(tmp_path / "new.sqlite3")
    db.execute("PRAGMA user_version=99")
    assert migrate(db) == 99
    assert db.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
