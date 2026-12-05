from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from case_registry import require_case
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

GENESIS_HASH = "0" * 64


def canonical_json(data: dict) -> bytes:
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def calculate_merkle_root(items: list[dict]) -> str:
    if not items:
        return sha256_hex(b"")

    level = [sha256_hex(canonical_json(item)) for item in items]

    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])

        level = [
            sha256_hex((level[i] + level[i + 1]).encode("ascii"))
            for i in range(0, len(level), 2)
        ]

    return level[0]


def block_payload(block: dict) -> dict:
    return {
        "block_id": block["block_id"],
        "block_number": block["block_number"],
        "created_at_utc": block["created_at_utc"],
        "previous_hash": block["previous_hash"],
        "merkle_root": block["merkle_root"],
        "record_count": block["record_count"],
        "created_by": block["created_by"],
    }


def calculate_block_hash(block: dict) -> str:
    return sha256_hex(canonical_json(block_payload(block)))


def init_blockchain_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS blocks (
                block_number INTEGER PRIMARY KEY,
                block_id TEXT NOT NULL UNIQUE,
                created_at_utc TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                merkle_root TEXT NOT NULL,
                record_count INTEGER NOT NULL,
                created_by TEXT NOT NULL,
                block_hash TEXT NOT NULL UNIQUE,
                public_key TEXT NOT NULL,
                signature TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS block_records (
                record_id INTEGER PRIMARY KEY AUTOINCREMENT,
                block_number INTEGER NOT NULL,
                record_json TEXT NOT NULL,
                FOREIGN KEY(block_number) REFERENCES blocks(block_number)
            )
        """)
        conn.commit()


def create_block(
    db_path: Path,
    records: list[dict],
    actor: str,
    private_key: Ed25519PrivateKey,
    *, registration_retry=False, lifecycle_retry=False,
) -> dict:
    if not records:
        raise ValueError("A block must contain at least one record.")

    if not actor.strip():
        raise ValueError("Block creator is required.")

    for record in records:
        if "case_id" in record or record.get("action") == "EVIDENCE_REGISTERED":
            require_case(db_path, record.get("case_id"))

    normalized_records = [json.loads(canonical_json(record)) for record in records]

    init_blockchain_db(db_path)

    with sqlite3.connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")

        if lifecycle_retry:
            if len(records)!=1 or records[0].get("schema")!="prooftrail.lifecycle.v1":
                raise ValueError("Invalid lifecycle entry")
            conn.execute("""CREATE TABLE IF NOT EXISTS lifecycle_operations (
                operation_id TEXT PRIMARY KEY, block_number INTEGER NOT NULL)""")
            previous=conn.execute("SELECT block_number FROM lifecycle_operations WHERE operation_id=?",
                                  (records[0]["operation_id"],)).fetchone()
            if previous:
                conn.row_factory=sqlite3.Row
                block=conn.execute("SELECT b.* FROM blocks b JOIN block_records r USING(block_number) "
                                   "WHERE b.block_number=? AND r.record_json=? AND b.created_by=? AND b.public_key=?",
                                   (previous[0],canonical_json(records[0]).decode(),actor.strip(),
                                    private_key.public_key().public_bytes_raw().hex())).fetchone()
                if not block:raise ValueError("Lifecycle operation ID already used")
                return dict(block)
        if registration_retry:
            if len(records) != 1 or records[0].get("action") != "EVIDENCE_REGISTERED":
                raise ValueError("Expected one registration")
            conn.row_factory = sqlite3.Row
            existing = conn.execute("""SELECT b.* FROM blocks b JOIN block_records r
                USING(block_number) WHERE r.record_json=?""",
                (canonical_json(records[0]).decode("utf-8"),)).fetchone()
            if existing:
                return dict(existing)

        previous = conn.execute("""
            SELECT block_number, block_hash
            FROM blocks ORDER BY block_number DESC LIMIT 1
        """).fetchone()

        block_number = previous[0] + 1 if previous else 1
        previous_hash = previous[1] if previous else GENESIS_HASH

        block = {
            "block_id": "BL-" + uuid.uuid4().hex[:16].upper(),
            "block_number": block_number,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "previous_hash": previous_hash,
            "merkle_root": calculate_merkle_root(normalized_records),
            "record_count": len(normalized_records),
            "created_by": actor.strip(),
        }

        block_hash = calculate_block_hash(block)
        signature = private_key.sign(block_hash.encode("ascii")).hex()

        public_key = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        ).hex()

        conn.execute("""
            INSERT INTO blocks (
                block_number, block_id, created_at_utc, previous_hash,
                merkle_root, record_count, created_by, block_hash,
                public_key, signature
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            block["block_number"], block["block_id"],
            block["created_at_utc"], block["previous_hash"],
            block["merkle_root"], block["record_count"],
            block["created_by"], block_hash, public_key, signature,
        ))

        conn.executemany("""
            INSERT INTO block_records (block_number, record_json)
            VALUES (?, ?)
        """, [
            (block_number, canonical_json(record).decode("utf-8"))
            for record in normalized_records
        ])

        if lifecycle_retry:
            conn.execute("INSERT INTO lifecycle_operations VALUES(?,?)",(records[0]["operation_id"],block_number))
        conn.commit()

    return {
        **block,
        "block_hash": block_hash,
        "public_key": public_key,
        "signature": signature,
    }


def verify_blockchain(db_path: Path) -> dict:
    init_blockchain_db(db_path)

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row

        blocks = conn.execute("""
            SELECT * FROM blocks ORDER BY block_number
        """).fetchall()

        previous_hash = GENESIS_HASH

        lifecycle_ids=set()
        for expected_number, row in enumerate(blocks, start=1):
            block = dict(row)

            if block["block_number"] != expected_number:
                return {
                    "valid": False,
                    "failed_block": block["block_number"],
                    "reason": "Block numbering is not continuous.",
                }

            if block["previous_hash"] != previous_hash:
                return {
                    "valid": False,
                    "failed_block": block["block_number"],
                    "reason": "Previous block hash does not match.",
                }

            payload = block_payload(block)
            calculated_hash = calculate_block_hash(payload)

            if calculated_hash != block["block_hash"]:
                return {
                    "valid": False,
                    "failed_block": block["block_number"],
                    "reason": "Block hash does not match.",
                }

            records = conn.execute("""
                SELECT record_json FROM block_records
                WHERE block_number = ? ORDER BY record_id
            """, (block["block_number"],)).fetchall()

            parsed_records = [json.loads(item["record_json"]) for item in records]

            for record in parsed_records:
                if record.get("schema")=="prooftrail.lifecycle.v1":
                    op=record.get("operation_id")
                    if not isinstance(op,str) or op in lifecycle_ids:
                        return dict(valid=False,failed_block=block["block_number"],reason="Repeated or missing lifecycle operation")
                    lifecycle_ids.add(op)
            if len(parsed_records) != block["record_count"]:
                return {
                    "valid": False,
                    "failed_block": block["block_number"],
                    "reason": "Block record count does not match.",
                }

            if calculate_merkle_root(parsed_records) != block["merkle_root"]:
                return {
                    "valid": False,
                    "failed_block": block["block_number"],
                    "reason": "Merkle root does not match.",
                }

            try:
                public_key = Ed25519PublicKey.from_public_bytes(
                    bytes.fromhex(block["public_key"])
                )
                public_key.verify(
                    bytes.fromhex(block["signature"]),
                    block["block_hash"].encode("ascii"),
                )
            except (ValueError, InvalidSignature):
                return {
                    "valid": False,
                    "failed_block": block["block_number"],
                    "reason": "Block signature verification failed.",
                }

            previous_hash = block["block_hash"]

    return {
        "valid": True,
        "checked_blocks": len(blocks),
        "latest_hash": previous_hash,
        "reason": "All blocks, Merkle roots, links and signatures verified.",
    }

def registration_checkpoint(db_path: Path) -> dict:
    """Export a verified ledger head for out-of-band pinning by the examiner."""
    result = verify_blockchain(db_path)
    if not result["valid"]:
        raise ValueError(result["reason"])
    return dict(schema="prooftrail.registration-head.v1",
                block_count=result["checked_blocks"], head_sha256=result["latest_hash"])


def attest(db_path,key,case,actor,operation_id,action,evidence,outcome,digest):
    import re
    if action not in {"INSPECT","INGEST","EXAMINE","REVIEW","PROOF_EXPORT","REPORT_EXPORT"}:
        raise ValueError("Unsupported custody operation")
    if str(uuid.UUID(operation_id))!=operation_id or not re.fullmatch("[a-f0-9]{64}",digest):
        raise ValueError("Invalid operation ID or artifact digest")
    record=dict(schema="prooftrail.lifecycle.v1",case_id=case,operation_id=operation_id,action=action,
                evidence=sorted(set(evidence)),outcome=outcome,artifact_sha256=digest)
    return create_block(db_path,[record],actor,key,lifecycle_retry=True)


def compare_checkpoint(db_path,trusted):
    if trusted.get("schema")!="prooftrail.registration-head.v1" or type(trusted.get("block_count"))!=int or trusted["block_count"]<0:
        raise ValueError("Malformed trusted checkpoint")
    head=registration_checkpoint(db_path)
    if head["block_count"]<trusted["block_count"]:raise ValueError("Ledger shortened since checkpoint")
    with sqlite3.connect(db_path) as conn:
        row=conn.execute("SELECT block_hash FROM blocks WHERE block_number=?",(trusted["block_count"],)).fetchone()
    expected=GENESIS_HASH if trusted["block_count"]==0 else row[0] if row else None
    if expected!=trusted["head_sha256"]:raise ValueError("Checkpoint diverges from ledger")
    return head
