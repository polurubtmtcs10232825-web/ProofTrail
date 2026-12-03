import sqlite3
import uuid
from pathlib import Path

import pytest

from case_registry import create_case, legacy_rows, list_cases, rename_case, require_case
from ingestors.csv_ingestors import ingest_chat
from ingestors.event_store import get_events, save_events
from vault.evidence_vault import list_evidence, sha256_bytes, store_evidence, verify_evidence


def test_case_isolation(tmp_path):
    db = tmp_path / "synthetic.db"
    root = tmp_path / "vault"
    a, b = [create_case(db, "../synthetic") for _ in range(2)]
    assert a != b
    rename_case(db, a, "Renamed")
    assert list_cases(db) == {a: "Renamed", b: "../synthetic"}
    records = [store_evidence(db, root, c, "same", c.encode(), "test", "") for c in (a, b)]
    for c, record in zip((a, b), records):
        assert [r["evidence_id"] for r in list_evidence(db, c)] == [record["evidence_id"]]
        assert Path(record["stored_path"]).parent == root / c
    with pytest.raises(ValueError):
        verify_evidence(db, records[0]["evidence_id"], b, root)
    source = Path(__file__).parent / "fixtures" / "synthetic_messages.csv"
    save_events(db, ingest_chat(source, a))
    save_events(db, ingest_chat(source, b))
    conflicting = dict(get_events(db, a)[0], case_id=b)
    with pytest.raises(ValueError, match="another case"):
        save_events(db, [conflicting])
    assert len(get_events(db, a)) == 2
    assert {r["case_id"] for r in get_events(db, b)} == {b}
    assert {r["case_id"] for r in get_events(db, a)} == {a}


@pytest.mark.parametrize("identity", [None, "", "bad", "a7c7afdd-1671-42ce-9739-a54d9d9904a9"])
def test_invalid_scope(tmp_path, identity):
    with pytest.raises(ValueError):
        require_case(tmp_path / "db", identity)


@pytest.mark.parametrize("name", ["../outside", "/absolute", r"..\outside", r"C:\outside",
                                  r"\\server\share", "CON", "item:stream", "dot. ", "雪"])
def test_name_is_metadata(tmp_path, name):
    db = tmp_path / "db"
    root = tmp_path / "vault"
    case = create_case(db, "../outside")
    sentinel = tmp_path / "outside"
    sentinel.write_bytes(b"unchanged")
    for payload in (b"\x00first", b"\xffsecond"):
        record = store_evidence(db, root, case, name, payload, "test", "")
        path = root / case / record["evidence_id"]
        assert path.read_bytes() == payload
        assert record["sha256"] == sha256_bytes(payload)
    assert len(list((root / case).iterdir())) == 2
    assert all(r["filename"] == name for r in list_evidence(db, case))
    assert sentinel.read_bytes() == b"unchanged"


def test_no_overwrite(tmp_path, monkeypatch):
    db = tmp_path / "db"
    case = create_case(db, "Synthetic")
    fixed = uuid.uuid4()
    monkeypatch.setattr(uuid, "uuid4", lambda: fixed)
    args = (db, tmp_path / "vault", case, "same")
    record = store_evidence(*args, b"first", "test", "")
    with pytest.raises(FileExistsError):
        store_evidence(*args, b"second", "test", "")
    assert Path(record["stored_path"]).read_bytes() == b"first"


def test_directory_link(tmp_path):
    db = tmp_path / "db"
    case = create_case(db, "Synthetic")
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "vault"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        pytest.skip(str(exc))
    with pytest.raises(ValueError):
        store_evidence(db, link, case, "file", b"x", "test", "")
    assert not list(outside.iterdir())


def test_legacy_exact_scope(tmp_path):
    db = tmp_path / "old.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE evidence (case_id TEXT)")
        conn.executemany("INSERT INTO evidence VALUES (?)", [("a/b",), ("a_b",)])
    original = db.read_bytes()
    create_case(db, "a_b")
    assert legacy_rows(db, "evidence", "a/b") == [{"case_id": "a/b"}]
    assert legacy_rows(db, "evidence", "a_b") == [{"case_id": "a_b"}]
    assert db.read_bytes() == original


def test_archived_signed_records_and_proof(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from vault.blockchain_ledger import create_block, verify_blockchain
    from reports.proof_engine import replay_proof

    ledger = tmp_path / "ledger.db"
    create_block(ledger, [{"action": "REGISTERED", "legacy_label": "Case A"}],
                 "Synthetic", Ed25519PrivateKey.generate())
    proof = tmp_path / "legacy.json"
    proof.write_bytes(b'{"case_id":"Case A"}')
    original = ledger.read_bytes(), proof.read_bytes()
    case = create_case(ledger, "Case A")
    with pytest.raises(ValueError, match="another case"):
        replay_proof(tmp_path / "events.db", proof, case)
    assert verify_blockchain(ledger)["valid"]
    assert original == (ledger.read_bytes(), proof.read_bytes())
