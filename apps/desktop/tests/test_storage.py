import csv

from sitwell_desktop.posture.engine import PostureEngine
from sitwell_desktop.storage import Store


def test_demo_and_camera_remain_separate_and_csv_keeps_source(tmp_path):
    store = Store(tmp_path / "test.db")
    engine = PostureEngine()
    engine.valid_seconds = 12.5
    engine.deviation_seconds = 2.5
    engine.alert_count = 1
    for source in ("demo", "camera"):
        sid = store.start(source, "screen")
        store.event(sid, "alert", "持续变化", 12)
        store.checkpoint(sid, engine, finish=True)
    assert len(store.sessions("camera")) == 1
    assert len(store.sessions("demo")) == 1
    dest = tmp_path / "export.csv"
    assert store.export(dest, "camera") == 1
    rows = list(csv.DictReader(dest.open(encoding="utf-8-sig")))
    assert rows[0]["source"] == "camera"
    assert float(rows[0]["valid_seconds"]) == 12.5
    assert rows[0]["ended_at"]
    store.close()


def test_interrupted_sessions_are_explicit_and_preferences_survive_clear(tmp_path):
    path = tmp_path / "test.db"
    store = Store(path)
    store.start("camera", "reading")
    store.save_settings({"sound": False, "hold_seconds": 25})
    store.close()
    store = Store(path)
    assert store.sessions()[0]["ended_at"] == "interrupted"
    store.clear_history()
    assert not store.sessions()
    assert store.load_settings()["hold_seconds"] == 25
    store.close()
