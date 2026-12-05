import ast
import uuid
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import vault.registration as registration
from case_registry import create_case
from ingestors.event_store import get_events, save_events
from vault.blockchain_ledger import verify_blockchain
from vault.evidence_vault import sha256_bytes, storage_path
from vault.registration import Foundation

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def setup(tmp_path):
    service = Foundation(tmp_path / "metadata.db", tmp_path / "vault",
                         tmp_path / "ledger.db", tmp_path / "events.db")
    case = create_case(service.db, "Training")
    key = Ed25519PrivateKey.generate()
    return service, case, lambda: key


def register(setup, data, operation=None, digest=""):
    service, case, key = setup
    return service.register(case, "same.csv", data, "Synthetic examiner", "Exercise",
                            key, operation or str(uuid.uuid4()), digest)


@pytest.mark.parametrize("kind,sample", [
    ("UPI", "data/samples/upi.csv"), ("CDR", "data/samples/cdr.csv"),
    ("SYSLOG", "data/samples/syslog.csv"), ("CHAT", "tests/fixtures/synthetic_messages.csv")])
def test_registered_source(setup, kind, sample):
    service, case, _ = setup
    data = (ROOT / sample).read_bytes()
    identity = register(setup, data, digest=sha256_bytes(data))
    assert storage_path(service.root, case, identity).read_bytes() == data
    assert verify_blockchain(service.ledger)["valid"]
    assert service.ingest(case, identity, kind, "Asia/Kolkata") == 2
    original = get_events(service.events, case)
    assert service.ingest(case, identity, kind, "Asia/Kolkata") == 2
    assert get_events(service.events, case) == original
    for event in original:
        meta = event["provenance"]
        assert event["source_evidence_id"] == identity
        assert meta["sha256"] == sha256_bytes(data)
        assert meta["logical_record"] == event["source_row"]
        assert meta["source_type"] == kind and meta["parser"] and meta["timezone"] == "Asia/Kolkata"
        assert meta["timestamp_precision"] == "second"
        assert event["event_time_utc"].endswith("+00:00")
        assert event["original_timestamp"] in data.decode()
        if kind == "UPI":
            assert meta["currency"] == "INR" and meta["amount_minor"] in (2000000, 1500000)


def test_two_cases_and_multiline(setup):
    service, case, key = setup
    other = create_case(service.db, "Training")
    data = b'timestamp,sender,receiver,amount,note\n2025-01-01T10:00Z,A,B,1.23,"first\nline"\n2025-01-01T10:00Z,A,B,1.23,second\n'
    ids = []
    for current in (case, case, other):
        identity = register((service, current, key), data)
        ids.append(identity)
        service.ingest(current, identity, "UPI")
    assert len(set(ids)) == 3
    with pytest.raises(ValueError):
        service.ingest(other, ids[0], "UPI")
    for current, count in [(case, 4), (other, 2)]:
        events = get_events(service.events, current)
        assert len({e["event_id"] for e in events}) == count
        assert {e["source_row"] for e in events} == {2, 3}
        for e in events:
            assert storage_path(service.root, current, e["source_evidence_id"]).read_bytes() == data
            assert e["provenance"]["amount_minor"] == 123


def test_hash_checks(setup):
    service, case, _ = setup
    with pytest.raises(ValueError, match="mismatch"):
        register(setup, b"abc", digest="wrong")
    identity = register(setup, b"abc")
    path = storage_path(service.root, case, identity)
    path.chmod(0o644)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest mismatch"):
        service.ingest(case, identity, "UPI")


@pytest.mark.parametrize("value,stamp", [("bad", "2025-01-01T10:00Z"), ("NaN", "2025-01-01T10:00Z"),
                                         ("1.111", "2025-01-01T10:00Z"), ("1", "yesterday"),
                                         ("1", "2025-01-01 10:00")])
def test_invalid_csv(setup, value, stamp):
    service, case, _ = setup
    identity = register(setup, f"timestamp,sender,receiver,amount\n{stamp},A,B,{value}\n".encode())
    with pytest.raises(ValueError):
        service.ingest(case, identity, "UPI")
    assert service.operation(case, identity)["ingestion"] == "INVALID"
    assert not get_events(service.events, case)


@pytest.mark.parametrize("boundary", ["publish", "metadata", "sign", "ledger_commit", "event_commit"])
def test_recovery(setup, monkeypatch, boundary):
    service, case, key = setup
    operation = str(uuid.uuid4())
    identity = "EV-" + uuid.UUID(operation).hex.upper()
    data = (ROOT / "data/samples/upi.csv").read_bytes()

    def interrupted(*args, **kwargs):
        raise RuntimeError("injected interruption")

    with monkeypatch.context() as patch:
        if boundary == "publish":
            patch.setattr(registration, "publish", interrupted)
        elif boundary == "metadata":
            patch.setattr(service, "resume", interrupted)
        elif boundary == "sign":
            setup = (service, case, interrupted)
        elif boundary == "ledger_commit":
            patch.setattr(service, "_custody", interrupted)
        else:
            original = registration.save_events

            def save_then_interrupt(*args, **kwargs):
                original(*args, **kwargs)
                interrupted()

            patch.setattr(registration, "save_events", save_then_interrupt)
        with pytest.raises(RuntimeError):
            register(setup, data, operation)
            service.ingest(case, identity, "UPI", "UTC")
    state = service.operation(case, identity)
    assert state["state"] == {"publish": "PENDING", "metadata": "PENDING", "sign": "STORED",
                              "ledger_commit": "STORED", "event_commit": "REGISTERED"}[boundary]
    register((service, case, key), data, operation)
    service.ingest(case, identity, "UPI", "UTC")
    assert len(get_events(service.events, case)) == 2
    assert verify_blockchain(service.ledger)["checked_blocks"] == 1
    assert service.operation(case, identity)["ingestion"] == "COMPLETE"


def test_legacy_and_conflicting_events(setup):
    service, case, _ = setup
    from ingestors.csv_ingestors import ingest_upi
    events = ingest_upi(ROOT / "data/samples/upi.csv", case)
    save_events(service.events, events)
    assert all("provenance" not in e for e in get_events(service.events, case))
    with pytest.raises(ValueError, match="Conflicting"):
        save_events(service.events, [dict(events[0], amount=999)])
    assert get_events(service.events, case)[0]["amount"] == events[0]["amount"]


def test_both_ui_paths_use_registration():
    tree = ast.parse((ROOT / "app.py").read_text(encoding="utf8"))
    calls = {node.args[0].id for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == "register_upload"}
    assert calls == {"uploaded", "timeline_file"}



def test_transaction_rollback_and_retry(setup):
    import sqlite3
    from ingestors.event_store import init_event_db
    service, case, _ = setup
    data = (ROOT / "data/samples/upi.csv").read_bytes()
    token = str(uuid.uuid4())
    with sqlite3.connect(service.db) as conn:
        conn.execute("CREATE TRIGGER stop BEFORE INSERT ON evidence BEGIN SELECT RAISE(ABORT,'stop'); END")
    with pytest.raises(sqlite3.IntegrityError):
        register(setup, data, token)
    identity = service.operations(case)[0]["id"]
    assert storage_path(service.root, case, identity).read_bytes() == data
    with sqlite3.connect(service.db) as conn:
        conn.execute("DROP TRIGGER stop")
    register(setup, data, token)
    init_event_db(service.events)
    with sqlite3.connect(service.events) as conn:
        conn.execute("""CREATE TRIGGER stop BEFORE INSERT ON events WHEN NEW.source_row=3
                     BEGIN SELECT RAISE(ABORT,'stop'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        service.ingest(case, identity, "UPI", "UTC")
    assert get_events(service.events, case) == []
    with sqlite3.connect(service.events) as conn:
        conn.execute("DROP TRIGGER stop")
    assert service.ingest(case, identity, "UPI", "UTC") == 2


def test_missing_registered_file_is_not_recreated(setup):
    service, case, _ = setup
    token = str(uuid.uuid4())
    identity = register(setup, b"synthetic", token)
    path = storage_path(service.root, case, identity)
    path.chmod(0o644)
    path.unlink()
    with pytest.raises(ValueError, match="missing"):
        register(setup, b"synthetic", token)
    assert not path.exists()


@pytest.mark.parametrize("raw", [b"sender,receiver,amount\\nA,B,1\\n",
                                 b"timestamp,sender,receiver,amount\\n2025-01-01T12:00Z,A,B\\n",
                                 b"timestamp,sender,receiver,amount\\n2025-01-01T12:00Z,A,B,1,extra\\n"])
def test_malformed_records(setup, raw):
    service, case, _ = setup
    identity = register(setup, raw)
    with pytest.raises(ValueError):
        service.ingest(case, identity, "UPI")
    assert not get_events(service.events, case)


def test_missing_custody_rejects_ingestion(setup):
    import sqlite3
    service, case, _ = setup
    identity = register(setup, (ROOT / "data/samples/upi.csv").read_bytes())
    with sqlite3.connect(service.ledger) as conn:
        conn.execute("DELETE FROM block_records")
    with pytest.raises(ValueError, match="custody"):
        service.ingest(case, identity, "UPI", "UTC")
    assert not get_events(service.events, case)
