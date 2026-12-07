"""Evidence-bound extension of the original local snapshot proof engine."""
import base64
import binascii
import csv
import hashlib
import json
import os
import re
import sqlite3
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from ingestors.budgets import (EVENT_ALLOWANCE, EVENT_COUNT, SNAPSHOT_EVENT_COUNT,
                               STANDARD_EVENT_COUNT, check_sources)
from ingestors.event_store import get_events
from vault.registration import VERSION, derive_events, publish
from verify.typed_claims import POLICY, RULES, case_uuid, decision, input_error, verify

SCHEMA = "prooftrail.bundle.v3"
LEGACY_SCHEMA = "prooftrail.bundle.v2"
LIMIT = 128 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("ingestors/common.py", "ingestors/csv_ingestors.py", "vault/registration.py",
           "verify/typed_claims.py", "reports/bound_proof.py", "ingestors/native.py", "reports/proof_support.py", "ingestors/budgets.py", "ingestors/communication_profiles.py")
# Exact released CSV implementation identity at the Phase 6 checkpoint.
LEGACY_HASHES = {
    "ingestors/common.py": "6afb23d51eb14e4b1781bd2488e329718e1f32643a74601330f1252147f7e18e",
    "ingestors/csv_ingestors.py": "cf04c42d0d2475e05ad79380ba9fbeba9231e7e861dbc97c567517f1624aecde",
    "vault/registration.py": "c6b26b89f96aaefc227636ac52227fde256230939f82c037e4570581f286f8a7",
    "verify/typed_claims.py": "4d2e115ba988f0cd4255300dfb9fc08d347b1137c846dffc9bbf4083f9a3e51a",
    "reports/bound_proof.py": "7a60916f36c20bd4460dc9972fdfce2f478d6f3d0b1d9653a0651648c3d7c6e1",
}

V3_PHASE6B_HASHES = dict(LEGACY_HASHES, **{
    "vault/registration.py":"57a72121b96725607e391b3b2f10869a791f8051d47fe8f50bacd217907d4077",
    "reports/bound_proof.py":"f1e427be8825d179d173112c342bfd42508ff1d5fba31aedca120e3ef7b01350",
    "ingestors/native.py":"934df26d6940170c0f9f44cbffc2e78696b521a27be272a4089215e3c78cad1c",
    "reports/proof_support.py":"72250cf8079e8270118cb9507ad16053c04369f1865547d6fc7caa9211e18ef2",
})
V3_PHASE6A_HASHES = dict(V3_PHASE6B_HASHES, **{
    "reports/bound_proof.py":"de53f293ccae68b9ee2270c43bbd0c0cf9b889ebaa759b2f979e9929d95bb3dd",
    "ingestors/native.py":"36e0c17b06ef47daba30a6db66a499f6ed8d18e1fee753d389e4f946f39b1d67",
})

V3_PHASE6C_HASHES=dict(V3_PHASE6B_HASHES, **{
    "ingestors/csv_ingestors.py":"8311637a693cb5b09f85c19c333fb738cdefcb9caf23eb67ae2ab9da4df43af4",
    "reports/bound_proof.py":"d3bceffc167444c049a177ca22f5778b01c741e2040a3220a116240790e49489",
    "ingestors/native.py":"762ba08e336d45db2d7869d83c4f4d6eb886465e303e2d097e9b6e60c2853159",
    "ingestors/budgets.py":"5366f43790c2e47660c86bad2a5769f75c77f210156c8c48b8af06fdb4cb2eed",
})
NEW_SOURCE_PARSERS={"eml-plain-v1","zeek-conn-jsonl-v1"}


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


def rebuild(case, sources, *, bounded=False):
    case_uuid(case)
    events, seen = [], set()
    if bounded:
        check_sources(len(sources),0,0)
        sizes=[s["registration"]["size_bytes"] for s in sources]
        if any(type(n)!=int or n<0 for n in sizes):
            raise ValueError("Invalid source length")
        check_sources(len(sources),sum(sizes),sum(len(s["bytes_base64"]) for s in sources))
    for item in sources:
        if set(item) != {"registration", "recipe", "bytes_base64"}:
            raise ValueError("Unexpected source fields")
        m = item["registration"]
        identity = m["evidence_id"]
        if (not re.fullmatch(r"EV-[0-9A-F]{32}", identity) or identity in seen
                or m["case_id"] != case or m["action"] != "EVIDENCE_REGISTERED"):
            raise ValueError("Unsafe or inconsistent acquisition identity")
        seen.add(identity)
        if bounded and len(item["bytes_base64"])!=4*((m["size_bytes"]+2)//3):
            raise ValueError("Encoded source length mismatch")
        data = base64.b64decode(item["bytes_base64"], validate=True)
        if len(data) != m["size_bytes"] or digest(data) != m["sha256"]:
            raise ValueError("Evidence digest mismatch")
        event_limit = EVENT_COUNT if item["recipe"].get("source_type") == "ZEEK_CONN" else STANDARD_EVENT_COUNT
        # This is a per-source parser allowance.  Subtracting prior case
        # events made a second valid Zeek acquisition fail before replay.
        token=EVENT_ALLOWANCE.set(event_limit if bounded else None)
        try:
            events.extend(derive_events(data,m,item["recipe"]))
        finally:
            EVENT_ALLOWANCE.reset(token)
    return sorted_events(events)


def freeze(foundation, case, claim, *, bounded=False):
    """Compare all completed acquisitions with one immutable SQLite event read."""
    error = input_error(case, claim)
    if error:
        return error, None
    try:
        ops = foundation.operations(case)
    except ValueError:
        return decision(claim["type"], "INVALID", "UNKNOWN_CASE"), None
    try:
        rows = get_events(foundation.events, case,
                          max_events=SNAPSHOT_EVENT_COUNT if bounded else None)
        sources = []
        decoded=encoded=0
        for op in sorted(ops, key=lambda row: row["id"]):
            if op["ingestion"] != "COMPLETE":
                continue
            if op["state"] != "REGISTERED":
                raise ValueError("Incomplete registration")
            op = foundation.operation(case, op["id"])
            m = json.loads(op["manifest"])
            foundation._custody(m, op["block_id"])
            if bounded:
                decoded+=m["size_bytes"]
                encoded+=4*((m["size_bytes"]+2)//3)
                check_sources(len(sources)+1,decoded,encoded)
            data, _ = foundation._verified_bytes(m)
            sources.append(dict(registration=m, recipe=json.loads(op["recipe"]),
                                bytes_base64=base64.b64encode(data).decode("ascii")))
        events = rebuild(case, sources,bounded=bounded)
        if canonical(events) != canonical(sorted_events(e for e in rows if e.get("provenance"))):
            raise ValueError("Stored events differ from source reconstruction")
    except (ValueError, OSError, LookupError, TypeError, csv.Error, sqlite3.Error) as exc:
        # Keep the failure class actionable without returning source content or
        # paths. The integrity decision remains fail-closed.
        detail = f"{type(exc).__name__}: {str(exc)[:160]}".replace("\n", " ")
        return decision(claim["type"], "INTEGRITY_FAILED", f"SOURCE_OR_SNAPSHOT_FAILED[{detail}]"), None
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
    destination=Path(path)
    stage=None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent,delete=False) as handle:
            stage=Path(handle.name)
            handle.write(document)
            handle.flush()
            os.fsync(handle.fileno())
        publish(stage,destination)
    finally:
        if stage is not None:
            stage.unlink(missing_ok=True)
    return digest(payload)


def unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate JSON field")
        result[name] = value
    return result


def replay_bundle(path, *, trusted_key=None, expected_digest=None, include_support=False):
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
                             "legacy_count", "sources", "identities"} or manifest["schema"] not in (SCHEMA, LEGACY_SCHEMA):
            raise ValueError("Unsupported manifest structure")
        trusted = identities()
        if manifest["schema"] == LEGACY_SCHEMA:
            if any(s["recipe"]["parser"] != VERSION for s in manifest["sources"]):
                raise ValueError("Historical bundles accept CSV recipes only")
            compatible=[LEGACY_HASHES]
        else:
            compatible=[trusted["source_sha256"]]
            parsers={s["recipe"]["parser"] for s in manifest["sources"]}
            if not parsers & NEW_SOURCE_PARSERS:
                compatible.extend([V3_PHASE6C_HASHES,V3_PHASE6B_HASHES])
                if "otrf-winevent-v1" not in parsers:
                    compatible.append(V3_PHASE6A_HASHES)
        supplied=manifest["identities"]["source_sha256"]
        if supplied not in compatible:
            raise ValueError("Unknown historical implementation identity")
        trusted["source_sha256"]=supplied
        if manifest["identities"] != trusted:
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
        if include_support:
            from reports.proof_support import finding_stage, proof_support
            return dict(decision=result, records=proof_support(claim,result,events),
                        finding_stage=finding_stage(result,True))
        return result
    except (InvalidSignature, TypeError, KeyError, AttributeError, LookupError, csv.Error,
            binascii.Error, OverflowError, RecursionError) as exc:
        raise ValueError("Bundle validation failed") from exc

