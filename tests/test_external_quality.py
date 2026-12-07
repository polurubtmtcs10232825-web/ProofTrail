from pathlib import Path

from ai_assistant.investigator import deterministic_summary, observation, search
from ingestors.native import derive_native
from reports.bound_proof import digest


DATASET = Path("benchmark_runs/graph6b-external/psh_windows_vault_web_credentials_2020-10-2819191483.json")


def snapshot():
    raw = DATASET.read_bytes()
    sha = digest(raw)
    manifest = {"case_id": "00000000-0000-4000-8000-000000000000",
                "evidence_id": "EV-" + "A" * 32, "filename": DATASET.name, "sha256": sha}
    recipe = {"parser": "otrf-winevent-v1", "source_type": "OTRF_WINDOWS", "timezone": None, "options": {}}
    events = derive_native(raw, manifest, recipe, digest)
    return {"case_id": manifest["case_id"], "snapshot": events, "legacy_count": 0}


def test_external_windows_metadata_and_direct_retrieval():
    snap = snapshot()
    assert len(snap["snapshot"]) == 120
    vault = search(snap, "Identify recorded Windows Vault credential enumeration and credential-reading activity", budget=18)
    assert {row["fields"]["EventID"] for row in vault.values()} >= {5381, 5382}
    assert all(row["host"] == "WORKSTATION5" for row in vault.values())
    cleared = search(snap, "Identify recorded security audit log clearing", budget=18)
    assert next(row for row in cleared.values() if row["fields"]["EventID"] == 1102)["actor"] == "wardog"


def test_external_deterministic_summary_is_specific_and_cited():
    snap = snapshot()
    aliases = search(snap, "Identify recorded security audit log clearing", budget=18)
    summary = deterministic_summary("Identify recorded security audit log clearing", aliases)
    assert summary and "Event ID 1102" in summary[0]["text"]
    assert summary[0]["refs"] and summary[0]["refs"][0] in aliases


def test_original_and_recorded_timestamps_remain_distinct():
    event = snapshot()["snapshot"][0]
    row = observation(event)
    assert row["timestamp"] == "2020-10-28T07:19:03.511Z"
    assert event["details_json"] and "UtcTime" not in event["message"]
    assert "2020-10-28 23:19:03.511" in event["details_json"] or "UtcTime" not in event["details_json"]
