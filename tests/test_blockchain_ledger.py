from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vault.blockchain_ledger import create_block, verify_blockchain


def test_create_and_verify_two_blocks(tmp_path):
    db = tmp_path / "blockchain.sqlite3"
    key = Ed25519PrivateKey.generate()

    first = create_block(
        db,
        [{"evidence_id": "EV-001", "action": "REGISTERED"}],
        "Investigator A",
        key,
    )

    second = create_block(
        db,
        [
            {"evidence_id": "EV-001", "action": "EXAMINED"},
            {"evidence_id": "EV-002", "action": "REGISTERED"},
        ],
        "Investigator B",
        key,
    )

    assert first["block_number"] == 1
    assert second["block_number"] == 2
    assert second["previous_hash"] == first["block_hash"]

    result = verify_blockchain(db)

    assert result["valid"] is True
    assert result["checked_blocks"] == 2


def test_empty_block_is_rejected(tmp_path):
    db = tmp_path / "empty.sqlite3"
    key = Ed25519PrivateKey.generate()

    with pytest.raises(ValueError):
        create_block(db, [], "Investigator A", key)


def test_modified_record_is_detected(tmp_path):
    import sqlite3

    db = tmp_path / "tamper.sqlite3"
    key = Ed25519PrivateKey.generate()

    create_block(
        db,
        [{"evidence_id": "EV-003", "action": "REGISTERED"}],
        "Investigator A",
        key,
    )

    with sqlite3.connect(db) as conn:
        conn.execute(
            "UPDATE block_records SET record_json = ? WHERE block_number = 1",
            ('{"action":"ALTERED","evidence_id":"EV-003"}',),
        )
        conn.commit()

    result = verify_blockchain(db)

    assert result["valid"] is False
    assert result["reason"] == "Merkle root does not match."
