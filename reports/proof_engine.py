
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import uuid

from reports.bound_proof import export_bundle, freeze, replay_bundle

from ingestors.event_store import get_events
from verify.claim_verifier import (
    verify_transfer,
    verify_call,
    verify_event_order,
)


def canonical_json(data):
    """Serialize data consistently for hashing."""
    return json.dumps(
        data,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def event_snapshot_hash(db_path, case_id):
    """
    Fingerprint the logical event records for a case.
    This avoids hashing SQLite's changing internal file metadata.
    """
    events = get_events(db_path, case_id)
    return sha256_text(canonical_json(events))


def run_claim(db_path, case_id, claim):
    """Run the appropriate deterministic verifier."""

    claim_type = claim["type"]

    if claim_type == "TRANSFER":
        return verify_transfer(
            db_path,
            case_id,
            claim["sender"],
            claim["receiver"],
            float(claim["amount"]),
        )

    if claim_type == "CALL":
        return verify_call(
            db_path,
            case_id,
            claim["party_a"],
            claim["party_b"],
        )

    if claim_type == "EVENT_ORDER":
        return verify_event_order(
            db_path,
            case_id,
            claim["first_event_id"],
            claim["second_event_id"],
        )

    raise ValueError(f"Unsupported claim type: {claim_type}")


def create_proof(db_path, reports_dir, case_id, claim):
    """Verify a claim and save a fingerprinted proof record."""

    result = run_claim(db_path, case_id, claim)

    proof = {
        "proof_id": str(uuid.uuid4()),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "case_id": case_id,
        "claim": claim,
        "result": result,
        "event_snapshot_sha256": event_snapshot_hash(
            db_path, case_id
        ),
    }

    # Hash the complete proof content before adding the hash field.
    proof["proof_sha256"] = sha256_text(canonical_json(proof))

    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)

    proof_path = reports_dir / f"{proof['proof_id']}.json"

    proof_path.write_text(
        json.dumps(proof, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    return proof, proof_path


def replay_proof(db_path, proof_path, case_id):
    """Check proof integrity, event snapshot and verification result."""

    proof_path = Path(proof_path)

    proof = json.loads(
        proof_path.read_text(encoding="utf-8")
    )

    if proof["case_id"] != case_id:
        raise ValueError("Proof belongs to another case")
    stored_hash = proof.get("proof_sha256")

    content_without_hash = {
        key: value
        for key, value in proof.items()
        if key != "proof_sha256"
    }

    calculated_hash = sha256_text(
        canonical_json(content_without_hash)
    )

    proof_integrity = stored_hash == calculated_hash

    current_snapshot_hash = event_snapshot_hash(
        db_path,
        proof["case_id"],
    )

    event_data_unchanged = (
        current_snapshot_hash == proof["event_snapshot_sha256"]
    )

    current_result = run_claim(
        db_path,
        proof["case_id"],
        proof["claim"],
    )

    original_result = proof["result"]

    same_verdict = (
        current_result["status"] == original_result["status"]
    )

    original_event_ids = sorted(
        item["event_id"]
        for item in original_result["supporting_events"]
    )

    replay_event_ids = sorted(
        item["event_id"]
        for item in current_result["supporting_events"]
    )

    same_supporting_events = (
        original_event_ids == replay_event_ids
    )

    replay_matches = (
        proof_integrity
        and event_data_unchanged
        and same_verdict
        and same_supporting_events
    )

    return {
        "assurance": "LEGACY_LOCAL_SNAPSHOT",
        "proof_id": proof["proof_id"],
        "proof_integrity": proof_integrity,
        "event_data_unchanged": event_data_unchanged,
        "same_verdict": same_verdict,
        "same_supporting_events": same_supporting_events,
        "original_verdict": original_result["status"],
        "replay_verdict": current_result["status"],
        "replay_matches": replay_matches,
        "current_event_snapshot_sha256": current_snapshot_hash,
        "stored_event_snapshot_sha256": proof["event_snapshot_sha256"],
    }
