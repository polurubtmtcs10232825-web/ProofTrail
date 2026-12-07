"""Machine-readable and Markdown report assembly for reviewed comparisons."""
import json


def assemble(*, case_id, objective, inventory, profile, analyses=(), comparison=None,
             vdea=None, selected=(), rejected=(), notes="", proofs=()):
    return {"schema": "prooftrail.dual-investigation.v1", "case_id": case_id,
            "objective": objective, "inventory": inventory, "dataset_profile": profile,
            "analyses": list(analyses), "comparison": comparison or {}, "vdea": vdea or {},
            "selected_findings": list(selected), "rejected_findings": list(rejected),
            "examiner_notes": str(notes)[:4000], "proofs": list(proofs),
            "verification_boundary": "Model interpretations remain unverified unless a proof replay is present."}


def markdown(report):
    lines = ["# ProofTrail dual-model investigation report", "",
             f"Case: {report['case_id']}", f"Objective: {report['objective']}", "",
             "## Dataset profile", ""]
    profile = report["dataset_profile"]
    for key in ("source_count", "record_count", "parsed_records", "rejected_records", "timestamp_range"):
        lines.append(f"- {key}: {profile.get(key, 'unavailable')}")
    lines += ["", "## Model analyses", ""]
    for analysis in report["analyses"]:
        lines += [f"### {analysis.get('model', 'unknown model')}", "",
                  str(analysis.get("summary", analysis.get("overview", "No accepted summary"))), ""]
        for claim in analysis.get("claims", analysis.get("candidates", [])):
            lines.append(f"- Claim: {json.dumps(claim, sort_keys=True, default=str)}")
    lines += ["", "## VDEA action trace", "", "```json",
              json.dumps(report["vdea"].get("trace", []), indent=2, sort_keys=True, default=str), "```",
              "", "## Examiner review", f"- Notes: {report['examiner_notes']}",
              f"- Selected findings: {len(report['selected_findings'])}",
              f"- Rejected findings: {len(report['rejected_findings'])}", "",
              "## Verification boundary", "", report["verification_boundary"]]
    return "\n".join(lines) + "\n"


def machine_json(report):
    return json.dumps(report, indent=2, sort_keys=True, default=str).encode()
