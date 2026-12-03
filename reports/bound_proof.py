"""Evidence-bound extension of the original local snapshot proof engine."""
import base64
import binascii
import csv
import hashlib
import json
import re
import sqlite3
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from ingestors.event_store import get_events
from vault.registration import VERSION, derive_events
from verify.typed_claims import POLICY, RULES, case_uuid, decision, input_error, verify

SCHEMA = "prooftrail.bundle.v2"
LIMIT = 128 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("ingestors/common.py", "ingestors/csv_ingestors.py", "vault/registration.py",
           "verify/typed_claims.py", "reports/bound_proof.py")


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identities():
    return dict(parser=VERSION, policy=POLICY, rules=RULES,
                source_sha256={name: digest((ROOT / name).read_bytes()) for name in SOURCES})


def sorted_events(events):
    return sorted(events, key=lambda e: e["event_id"])


def rebuild(case, sources):
    case_uuid(case)
    events, seen = [], set()
    for item in sources:
        if set(item) != {"registration", "recipe", "bytes_base64"}:
            raise ValueError("Unexpected source fields")
        m = item["registration"]
        identity = m["evidence_id"]
        if (not re.fullmatch(r"EV-[0-9A-F]{32}", identity) or identity in seen
                or m["case_id"] != case or m["action"] != "EVIDENCE_REGISTERED"):
            raise ValueError("Unsafe or inconsistent acquisition identity")
        seen.add(identity)
        data = base64.b64decode(item["bytes_base64"], validate=True)
        if len(data) != m["size_bytes"] or digest(data) != m["sha256"]:
            raise ValueError("Evidence digest mismatch")
        events.extend(derive_events(data, m, item["recipe"]))
    return sorted_events(events)


def freeze(foundation, case, claim):
    """Compare all completed acquisitions with one immutable SQLite event read."""
    error = input_error(case, claim)
    if error:
        return error, None
    try:
        ops = foundation.operations(case)
    except ValueError:
        return decision(claim["type"], "INVALID", "UNKNOWN_CASE"), None
    try:
        rows = get_events(foundation.events, case)
        sources = []
        for op in sorted(ops, key=lambda row: row["id"]):
            if op["ingestion"] != "COMPLETE":
                continue
            if op["state"] != "REGISTERED":
                raise ValueError("Incomplete registration")
            op = foundation.operation(case, op["id"])
            m = json.loads(op["manifest"])
            foundation._custody(m, op["block_id"])
            data, _ = foundation._verified_bytes(m)
            sources.append(dict(registration=m, recipe=json.loads(op["recipe"]),
                                bytes_base64=base64.b64encode(data).decode("ascii")))
        events = rebuild(case, sources)
        if canonical(events) != canonical(sorted_events(e for e in rows if e.get("provenance"))):
            raise ValueError("Stored events differ from source reconstruction")
    except (ValueError, OSError, LookupError, TypeError, csv.Error, sqlite3.Error):
        return decision(claim["type"], "INTEGRITY_FAILED", "SOURCE_OR_SNAPSHOT_FAILED"), None
    legacy = sum(not e.get("provenance") for e in rows)
    try:
        result = verify(case, claim, events, legacy)
    except (ValueError, OverflowError):
        return decision(claim["type"], "INTEGRITY_FAILED", "UNUSABLE_EVENT_OBSERVATION"), None
    return result, dict(schema=SCHEMA, case_id=case, claim=claim, decision=result,
                        snapshot=events, legacy_count=legacy, sources=sources, identities=identities())


def export_bundle(path, manifest, key):
    payload = canonical(manifest)
    document = canonical(dict(manifest=manifest, signature=key.sign(payload).hex()))
    if len(document) > LIMIT:
        raise ValueError("Bundle exceeds supported size")
    with Path(path).open("xb") as handle:
        handle.write(document)
    return digest(payload)


def unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate JSON field")
        result[name] = value
    return result


def replay_bundle(path, *, trusted_key=None, expected_digest=None):
    if trusted_key is None and expected_digest is None:
        raise ValueError("External trust input required")
    try:
        with Path(path).open("rb") as handle:
            raw = handle.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("Bundle exceeds supported size")
        envelope = json.loads(raw, object_pairs_hook=unique_object)
        if set(envelope) != {"manifest", "signature"}:
            raise ValueError("Invalid envelope")
        manifest = envelope["manifest"]
        signature = bytes.fromhex(envelope["signature"])
        if len(signature) != 64:
            raise ValueError("Invalid signature length")
        payload = canonical(manifest)
        if expected_digest is not None and digest(payload) != expected_digest:
            raise ValueError("Manifest digest mismatch")
        if trusted_key is not None:
            Ed25519PublicKey.from_public_bytes(trusted_key).verify(signature, payload)
        if set(manifest) != {"schema", "case_id", "claim", "decision", "snapshot",
                             "legacy_count", "sources", "identities"} or manifest["schema"] != SCHEMA:
            raise ValueError("Unsupported manifest structure")
        if manifest["identities"] != identities():
            raise ValueError("Untrusted parser, verifier or policy identity")
        case, claim = manifest["case_id"], manifest["claim"]
        legacy = manifest["legacy_count"]
        if input_error(case, claim) or type(legacy) is not int or legacy < 0:
            raise ValueError("Invalid claim or legacy count")
        events = rebuild(case, manifest["sources"])
        if canonical(events) != canonical(manifest["snapshot"]):
            raise ValueError("Frozen snapshot mismatch")
        result = verify(case, claim, events, legacy)
        if canonical(result) != canonical(manifest["decision"]):
            raise ValueError("Deterministic decision mismatch")
        return result
    except (InvalidSignature, TypeError, KeyError, AttributeError, LookupError, csv.Error,
            binascii.Error, OverflowError, RecursionError) as exc:
        raise ValueError("Bundle validation failed") from exc

