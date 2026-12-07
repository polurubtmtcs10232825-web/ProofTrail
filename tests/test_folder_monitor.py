from ai_assistant.folder_monitor import FolderMonitor, MonitorConfig


def test_monitor_requires_existing_approved_directory(tmp_path):
    class Noop: pass
    try:
        FolderMonitor(Noop(), "case", MonitorConfig(str(tmp_path / "missing"), "UPI"), tmp_path / "s.json", lambda: None)
    except ValueError as exc:
        assert "directory" in str(exc)
    else:
        raise AssertionError("missing directory accepted")


def test_monitor_starts_pauses_and_persists_state(tmp_path):
    class Noop: pass
    monitor = FolderMonitor(Noop(), "case", MonitorConfig(str(tmp_path), "UPI"), tmp_path / "s.json", lambda: None)
    assert monitor.start()["running"]
    assert monitor.pause()["paused"]
    assert monitor.stop()["running"] is False
    assert (tmp_path / "s.json").is_file()


def test_monitor_deduplicates_completed_file(tmp_path):
    class Foundation:
        def __init__(self): self.registered = 0
        def register(self, *args): self.registered += 1; return "EV-1"
        def ingest(self, *args): return 1
    source = tmp_path / "events.csv"; source.write_text("x")
    foundation = Foundation()
    monitor = FolderMonitor(foundation, "case", MonitorConfig(str(tmp_path), "UPI", 0),
                            tmp_path / "state.json", lambda: None)
    monitor.start(); monitor.poll(); monitor.poll()
    assert foundation.registered == 1
    assert monitor.status()["processed"] == 1
