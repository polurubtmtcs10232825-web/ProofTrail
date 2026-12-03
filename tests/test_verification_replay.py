import base64
import copy
import json
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from case_registry import create_case
from ingestors.csv_ingestors import ingest_upi
from ingestors.event_store import get_events, save_events
from reports.bound_proof import canonical
from reports.proof_engine import export_bundle, freeze, replay_bundle
from vault.evidence_vault import storage_path
from vault.registration import Foundation
from verify.typed_claims import verify

ROOT = Path(__file__).resolve().parents[1]
HEADER = "timestamp,sender,receiver,amount,status,transaction_id\n"
GOOD = "2026-01-01T12:00:00Z,a,b,12.30,SUCCESS,tx-1\n"
TRANSFER = dict(type="TRANSFER", sender="a", receiver="b", amount_minor=1230,
                currency="INR", status="SUCCESS")


@pytest.fixture
def setup(tmp_path):
    service = Foundation(tmp_path / "meta.db", tmp_path / "vault",
                         tmp_path / "ledger.db", tmp_path / "events.db")
    return service, create_case(service.db, "Synthetic"), Ed25519PrivateKey.generate()


def acquire(setup, content, kind="UPI"):
    service, case, key = setup
    identity = service.register(case, "synthetic.csv", content.encode(), "Examiner", "",
                                lambda: key, str(uuid.uuid4()))
    service.ingest(case, identity, kind)
    return identity


def test_transfer_scope_duplicates_and_conflicts(setup):
    service, case, _ = setup
    acquire(setup, HEADER + GOOD)
    acquire(setup, HEADER + GOOD)
    result, _ = freeze(service, case, TRANSFER)
    assert result["status"] == "VERIFIED"
    assert len(result["supporting_events"]) == 2
    assert result["warnings"] == ["DUPLICATE_RECORDS_NOT_CORROBORATION"]
    assert freeze(service, case, dict(TRANSFER, currency="USD"))[0]["status"] == "INSUFFICIENT"
    acquire(setup, HEADER + GOOD.replace("tx-1", "tx-2"))
    assert freeze(service, case, TRANSFER)[0]["status"] == "AMBIGUOUS"
    exact = dict(TRANSFER, transaction_id="tx-1")
    acquire(setup, HEADER + GOOD.replace("SUCCESS", "FAILED"))
    result, manifest = freeze(service, case, exact)
    assert result["status"] == "CONFLICTING" and result["contradictory_events"]
    assert verify(case, exact, reversed(manifest["snapshot"])) == result
    assert freeze(service, case, exact)[0] == result


def test_status_and_identity(setup):
    service, case, _ = setup
    acquire(setup, HEADER + GOOD.replace("SUCCESS", "FAILED"))
    exact = dict(TRANSFER, transaction_id="tx-1")
    assert freeze(service, case, exact)[0]["status"] == "REFUTED"
    assert freeze(service, case, dict(exact, status="FAILED"))[0]["status"] == "VERIFIED"
    assert freeze(service, case, dict(exact, currency="USD"))[0]["status"] == "REFUTED"
    assert freeze(service, case, TRANSFER)[0]["status"] == "INSUFFICIENT"
    other = create_case(service.db, "Synthetic")
    assert freeze(service, other, exact)[0]["status"] == "INSUFFICIENT"
    assert freeze(service, case, dict(exact, amount_minor=True))[0]["status"] == "INVALID"
    assert freeze(service, case, dict(type="FREE_TEXT"))[0]["status"] == "UNSUPPORTED_TYPE"
    assert freeze(service, str(uuid.uuid4()), exact)[0]["reason"] == "UNKNOWN_CASE"


def test_calls_and_time_intervals(setup):
    service, case, _ = setup
    acquire(setup, HEADER + GOOD.replace("12:00:00", "12:00"))
    acquire(setup, "timestamp,caller,receiver,duration_seconds,call_id\n"
            "2026-01-01T11:59:59.500Z,a,b,1,c1\n"
            "2026-01-01T12:00:10Z,a,b,1,c2\n"
            "2026-01-01T13:00:00Z,x,y,1,c3\n", "CDR")
    events = get_events(service.events, case)
    ids = {e["original_timestamp"]: e["event_id"] for e in events}
    anchor = ids["2026-01-01T12:00Z"]
    early = ids["2026-01-01T11:59:59.500Z"]
    uncertain = ids["2026-01-01T12:00:10Z"]
    late = ids["2026-01-01T13:00:00Z"]
    call = dict(type="CALL_BEFORE", party_a="a", party_b="b", direction="A_TO_B",
                anchor_event_id=anchor, start="2026-01-01T00:00Z", end="2026-01-01T12:00Z")
    assert freeze(service, case, call)[0]["status"] == "VERIFIED"
    unbounded = {k: v for k, v in call.items() if k not in {"start", "end"}}
    assert freeze(service, case, unbounded)[0]["status"] == "AMBIGUOUS"
    assert freeze(service, case, dict(call, party_a="x", party_b="y"))[0]["status"] == "INSUFFICIENT"
    assert freeze(service, case, dict(call, event_id=late))[0]["status"] == "REFUTED"
    lookup = dict(type="TIME_ORDER", first_event_id=anchor, second_event_id=uncertain)
    assert freeze(service, case, lookup)[0]["reason"] == "TIME_INTERVALS_OVERLAP"
    assert freeze(service, case, dict(lookup, second_event_id=early))[0]["status"] == "REFUTED"
    assert verify(case, call, events + [next(e for e in events if e["event_id"] == late)])["status"] == "VERIFIED"
    repeated = [e for e in events if e["event_id"] == anchor][0]
    assert verify(case, call, events + [repeated])["status"] == "AMBIGUOUS"


def test_legacy_and_modified_original(setup, tmp_path):
    service, case, _ = setup
    old = tmp_path / "legacy.csv"
    old.write_text(HEADER + GOOD)
    save_events(service.events, ingest_upi(old, case))
    assert freeze(service, case, TRANSFER)[0]["reason"] == "INCOMPLETE_LEGACY_LINEAGE"
    identity = acquire(setup, HEADER + GOOD)
    path = storage_path(service.root, case, identity)
    path.chmod(0o644)
    path.write_bytes(b"modified")
    result, manifest = freeze(service, case, TRANSFER)
    assert result["status"] == "INTEGRITY_FAILED" and manifest is None


def test_standalone_replay(setup, tmp_path):
    service, case, key = setup
    acquire(setup, HEADER + GOOD)
    expected, manifest = freeze(service, case, TRANSFER)
    assert expected["status"] == "VERIFIED"
    offline = tmp_path / "offline"
    offline.mkdir()
    path = offline / "sample.ptbundle"
    fingerprint = export_bundle(path, manifest, key)
    assert replay_bundle(path, expected_digest=fingerprint) == expected
    with pytest.raises(ValueError):
        replay_bundle(path, trusted_key=Ed25519PrivateKey.generate().public_key().public_bytes_raw())
    process = subprocess.run([sys.executable, str(ROOT / "replay_bundle.py"), path.name,
                              "--trusted-key", key.public_key().public_bytes_raw().hex()],
                             cwd=offline, check=True, capture_output=True, text=True, timeout=20)
    assert json.loads(process.stdout) == expected
    assert sorted(p.name for p in offline.iterdir()) == [path.name]


@pytest.mark.parametrize("changed", ["evidence", "provenance", "snapshot", "claim", "decision",
                                     "signature", "unsigned_manifest", "parser", "policy",
                                     "verifier", "unsafe_path", "extra_path"])
def test_bundle_tampering(setup, tmp_path, changed):
    service, case, key = setup
    acquire(setup, HEADER + GOOD)
    _, manifest = freeze(service, case, TRANSFER)
    path = tmp_path / "edited.ptbundle"
    original_signature = key.sign(canonical(manifest)).hex()
    edited = copy.deepcopy(manifest)
    if changed == "evidence":
        edited["sources"][0]["bytes_base64"] = base64.b64encode(b"modified").decode()
    elif changed == "provenance":
        edited["snapshot"][0]["provenance"]["logical_record"] = 99
    elif changed == "snapshot":
        edited["snapshot"].clear()
    elif changed in ("claim", "unsigned_manifest"):
        edited["claim"]["amount_minor"] = 99
    elif changed == "decision":
        edited["decision"]["reason"] = "invented"
    elif changed in ("parser", "policy"):
        edited["identities"][changed] = "unknown"
    elif changed == "verifier":
        edited["identities"]["source_sha256"]["verify/typed_claims.py"] = "0" * 64
    elif changed == "unsafe_path":
        edited["sources"][0]["registration"]["evidence_id"] = "../escape"
    elif changed == "extra_path":
        edited["sources"][0]["path"] = "..\\escape"
    signature = key.sign(canonical(edited)).hex()
    if changed == "signature":
        signature = "00" * 64
    elif changed == "unsigned_manifest":
        signature = original_signature
    path.write_bytes(canonical(dict(manifest=edited, signature=signature)))
    with pytest.raises(ValueError):
        replay_bundle(path, trusted_key=key.public_key().public_bytes_raw())
    assert not (tmp_path.parent / "escape").exists()



def test_explicit_clock_uncertainty_and_unknown_status(setup):
    service, case, _ = setup
    acquire(setup, HEADER + GOOD.replace("SUCCESS", "PENDING"))
    acquire(setup, HEADER + GOOD.replace("12:00:00", "12:00:02").replace("tx-1", "tx-2"))
    first, second = get_events(service.events, case)
    exact = dict(TRANSFER, event_id=first["event_id"])
    assert freeze(service, case, exact)[0]["status"] == "INSUFFICIENT"
    assert freeze(service, case, dict(exact, status="RECORDED"))[0]["status"] == "VERIFIED"
    ordering = dict(type="TIME_ORDER", first_event_id=first["event_id"],
                    second_event_id=second["event_id"])
    assert freeze(service, case, ordering)[0]["status"] == "VERIFIED"
    assert freeze(service, case, dict(ordering, clock_uncertainty_ms=1000))[0]["status"] == "INSUFFICIENT"


def test_live_snapshot_mismatch_fails_closed(setup):
    import sqlite3
    service, case, _ = setup
    acquire(setup, HEADER + GOOD)
    with sqlite3.connect(service.events) as conn:
        conn.execute("UPDATE events SET amount=99")
    result, manifest = freeze(service, case, TRANSFER)
    assert result["status"] == "INTEGRITY_FAILED"
    assert manifest is None
