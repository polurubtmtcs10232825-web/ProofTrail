import sqlite3
from datetime import datetime, timezone

from auth import (AuthStore, clear_sensitive_state, reset_lock, reset_workspace,
                  workspace_is_designated_demo)
from vault.blockchain_ledger import init_blockchain_db
from vault.evidence_vault import init_db
from ingestors.event_store import init_event_db


def test_demo_accounts_authenticate_and_hashes_are_not_plaintext(tmp_path):
    store = AuthStore(tmp_path / "auth.sqlite3")
    assert store.authenticate("analyst1", "analyst1", "s1")[0]
    assert store.authenticate("analyst2", "analyst2", "s2")[0]
    with sqlite3.connect(tmp_path / "auth.sqlite3") as db:
        rows = db.execute("SELECT salt,password_hash FROM accounts").fetchall()
    assert all(len(salt) == 16 and len(digest) == 32 for salt, digest in rows)
    assert all(digest != b"analyst1" and digest != b"analyst2" for _, digest in rows)


def test_invalid_unknown_empty_and_bounded_throttle(tmp_path):
    store = AuthStore(tmp_path / "auth.sqlite3")
    assert not store.authenticate("analyst1", "bad", "s")[0]
    assert not store.authenticate("unknown", "bad", "s")[0]
    assert not store.authenticate("", "", "s")[0]
    for _ in range(2):
        store.authenticate("analyst1", "bad", "s")
    assert store.authenticate("analyst1", "analyst1", "s")[2] == "throttled"
    assert store.authenticate("analyst1", "analyst1", "s", now=datetime.now(timezone.utc).timestamp() + 61)[0]


def test_audit_events_and_session_cleanup_are_isolated(tmp_path):
    store = AuthStore(tmp_path / "auth.sqlite3")
    store.authenticate("analyst1", "analyst1", "one")
    store.authenticate("analyst2", "analyst2", "two")
    store.audit("analyst1", "logout", "one")
    with sqlite3.connect(tmp_path / "auth.sqlite3") as db:
        events = [row[0] for row in db.execute("SELECT event FROM auth_audit")]
    assert "login_success" in events and "logout" in events
    session = {"authenticated": {"username": "analyst1"}, "active_case": "case", "gated_receipts": [], "safe": 1}
    clear_sensitive_state(session)
    assert session == {"authenticated": {"username": "analyst1"}, "safe": 1}


def test_workstation_keeps_six_modules():
    source = open("app.py", encoding="utf-8").read()
    for label in ("Upload Evidence", "Evidence Register & Hash Value Integrity", "Event Timeline & Dataset Analysis", "AI Investigation Bot", "Claim Verifier", "Relationship Graph"):
        assert label in source


def test_reset_requires_designation_and_preserves_auth_accounts_and_keys(tmp_path):
    assert not workspace_is_designated_demo(tmp_path)
    (tmp_path / ".prooftrail-demo-workspace").write_text("demo", encoding="utf-8")
    (tmp_path / "vault" / "keys").mkdir(parents=True)
    (tmp_path / "vault" / "keys" / "signing.pem").write_text("key", encoding="utf-8")
    auth = AuthStore(tmp_path / "auth.sqlite3")
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "result.md").write_text("result", encoding="utf-8")
    archive, counts = reset_workspace(tmp_path, init_db=init_db, init_event_db=init_event_db, init_blockchain_db=init_blockchain_db)
    assert archive.exists() and counts["reports"] == 1
    assert (tmp_path / "vault" / "keys" / "signing.pem").exists()
    assert (tmp_path / "reports" / "result.md").exists() is False
    assert auth.authenticate("analyst1", "analyst1", "reset-test")[0]
    assert (tmp_path / "prooftrail.sqlite3").exists()


def test_reset_rejects_symlink_and_lock_is_exclusive(tmp_path):
    (tmp_path / ".prooftrail-demo-workspace").write_text("demo", encoding="utf-8")
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "outside").symlink_to(tmp_path.parent, target_is_directory=True)
    try:
        reset_workspace(tmp_path, init_db=init_db, init_event_db=init_event_db, init_blockchain_db=init_blockchain_db)
    except ValueError as exc:
        assert "symlink" in str(exc)
    else:
        raise AssertionError("symlink workspace should be rejected")
    (tmp_path / "reports" / "outside").unlink()
    with reset_lock(tmp_path):
        try:
            with reset_lock(tmp_path):
                raise AssertionError("second reset lock unexpectedly acquired")
        except BlockingIOError:
            pass


def test_backup_failure_aborts_before_active_clear(tmp_path, monkeypatch):
    (tmp_path / ".prooftrail-demo-workspace").write_text("demo", encoding="utf-8")
    init_db(tmp_path / "prooftrail.sqlite3")
    original = __import__("auth").tarfile.open
    calls = {"n": 0}
    def fail_once(*args, **kwargs):
        calls["n"] += 1
        raise OSError("simulated archive failure")
    monkeypatch.setattr(__import__("auth").tarfile, "open", fail_once)
    try:
        reset_workspace(tmp_path, init_db=init_db, init_event_db=init_event_db, init_blockchain_db=init_blockchain_db)
    except OSError:
        pass
    else:
        raise AssertionError("archive failure should abort reset")
    assert (tmp_path / "prooftrail.sqlite3").exists()
    monkeypatch.setattr(__import__("auth").tarfile, "open", original)
