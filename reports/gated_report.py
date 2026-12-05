"""Replay-backed findings and escaped Markdown for the existing report pipeline."""
import json
import re
import tempfile
from pathlib import Path

from ai_assistant.gated import capture, snapshot_id
from reports.bound_proof import LIMIT, replay_bundle


def literal(value):
    text = " ".join(str(value).splitlines())
    text = re.sub(r"[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]", " ", text)
    return re.sub(r"([!\"#$%&'()*+,\-./:;<=>?@\[\\\]^`_{|}~])", r"\\\1", text)


def verified_findings(foundation, case, receipts):
    if not receipts:
        return [], 0
    try:
        current = snapshot_id(capture(foundation, case))
    except ValueError:
        return [], len(receipts)
    findings, rejected, seen = [], 0, set()
    for receipt in receipts:
        try:
            # Replay and extract the claim from the exact same bytes.
            with Path(receipt["path"]).open("rb") as handle:
                content = handle.read(LIMIT + 1)
            if len(content) > LIMIT:
                raise ValueError("Bundle exceeds size limit")
            with tempfile.TemporaryDirectory() as folder:
                copy = Path(folder) / "report.ptbundle"
                copy.write_bytes(content)
                result = replay_bundle(copy, trusted_key=bytes.fromhex(receipt["key"]),
                                       expected_digest=receipt["digest"])
            manifest = json.loads(content)["manifest"]
            snapshot = {k: v for k, v in manifest.items() if k not in {"claim", "decision"}}
            if (result["status"] != "VERIFIED" or manifest["case_id"] != case
                    or snapshot_id(snapshot) != current):
                raise ValueError("Proof is stale, foreign or not verified")
            if receipt["digest"] not in seen:
                findings.append(dict(claim=manifest["claim"], decision=result, digest=receipt["digest"]))
                seen.add(receipt["digest"])
        except (ValueError, OSError, TypeError, KeyError):
            rejected += 1
    return findings, rejected


def statement(claim):
    kind = claim["type"]
    if kind == "TRANSFER":
        return (f"UPI records support {claim['sender']} to {claim['receiver']}, "
                f"{claim['amount_minor']} minor units {claim['currency']}, status {claim['status']}.")
    if kind == "CALL_BEFORE":
        return (f"CDR records support a {claim['direction']} call for {claim['party_a']} and "
                f"{claim['party_b']} before event {claim['anchor_event_id']}.")
    return f"Recorded time intervals place {claim['first_event_id']} before {claim['second_event_id']}."


def report_sections(foundation, case, receipts, run, notes):
    findings, rejected = verified_findings(foundation, case, receipts)
    lines = ["## Verified factual findings", ""]
    for finding in findings:
        claim = finding["claim"]
        lines.append("- " + literal(statement(claim)))
        lines.append("  - Claim scope: " + literal(json.dumps(claim, sort_keys=True)))
        lines.append("  - Manifest SHA-256: " + finding["digest"])
        for ref in finding["decision"]["supporting_events"]:
            lines.append("  - " + literal(f"{ref['evidence_id']} record {ref['logical_record']} "
                                           f"event {ref['event_id']}"))
    if not findings:
        lines.append("No current findings passed proof replay.")
    if rejected:
        lines.append(f"{rejected} proof receipt(s) failed the current report check.")

    run = run if run and run["case_id"] == case else {}
    lines.extend(["", "## Unverified AI narrative", "",
                  literal(run.get("narrative") or "No narrative recorded."),
                  "", "## Investigative patterns and leads", ""])
    if run:
        lines.append("Historical investigation snapshot: " + literal(run["snapshot_id"]))
    for lead in run.get("patterns", {}).get("leads", []):
        refs = ", ".join(f"{r['evidence_id']} record {r['logical_record']}" for r in lead["references"])
        lines.append("- " + literal(f"Unverified lead {lead['kind']}: {refs}"))
    lines.extend(["", "## Conflicting, insufficient and other reviewable proposals", ""])
    for item in run.get("proposals", []):
        result = item["decision"]
        if result["status"] != "VERIFIED":
            lines.append("- " + literal(f"{result['status']} {result['reason']}: {item['claim']}"))
            for ref in result.get("contradictory_events", []) + result.get("supporting_events", []):
                lines.append("  - " + literal(f"{ref['evidence_id']} record {ref['logical_record']}"))
    if run.get("model_error"):
        lines.append("- " + literal(run["model_error"]))
    lines.extend(["", "## Human reviewer notes", "", literal(notes or "No notes entered."), ""])
    return lines

