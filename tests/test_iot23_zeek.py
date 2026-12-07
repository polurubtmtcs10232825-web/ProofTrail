import json
import time
import uuid
from pathlib import Path

from ai_assistant.profiling import profile
from graphs.relationship_graph import build_relationship_graph, generate_graph_html
from reports.bound_proof import rebuild
import base64
from ingestors.native import derive_native, parse
from reports.bound_proof import digest
from ingestors.event_store import init_event_db, save_events
from case_registry import create_case
from ai_assistant.gated import capture
from vault.registration import Foundation
from vault.evidence_vault import init_db
from vault.signing_identity import load_or_create_signing_key


DATASET = Path("benchmark_runs/iot23-external/conn-analysis.log")


def derived_events(tmp_path):
    data = DATASET.read_bytes()
    case = create_case(tmp_path / "prooftrail.sqlite3", "IoT-23 test")
    evidence = "EV-" + "B" * 32
    sha = digest(data)
    manifest = {"case_id": case, "evidence_id": evidence, "filename": DATASET.name,
                "sha256": sha, "size_bytes": len(data)}
    recipe = {"parser": "zeek-conn-v2", "source_type": "ZEEK_CONN", "timezone": None, "options": {}}
    events = derive_native(data, manifest, recipe, digest)
    db = tmp_path / "events.sqlite3"
    init_event_db(db)
    save_events(db, events, acquisition=manifest)
    return data, events, db, case


def test_real_iot23_ascii_ingestion_and_profile(tmp_path):
    data, events, _, _ = derived_events(tmp_path)
    assert len(list(parse(data, "ZEEK_CONN", None, {}))) == 10403
    assert len(events) == 10403
    assert all(event["provenance"]["sha256"] == digest(data) for event in events)
    result = profile(events)
    assert result["network"]["unique_source_ips"] == 2
    assert result["network"]["protocols"] == {"udp": 2179, "tcp": 8224}
    assert result["network"]["connection_states"] == {"SF": 2162, "OTH": 2, "S0": 8239}


def test_iot23_relationship_graph_aggregates_directed_connections(tmp_path):
    _, _, db, case = derived_events(tmp_path)
    graph = build_relationship_graph(db, case)
    assert graph.number_of_nodes() == 10
    assert graph.number_of_edges() == 9
    edge = graph["192.168.100.113"]["178.128.185.250"]
    assert any(value["count"] == 4112 and len(value["evidence_refs"]) == 4112 for value in edge.values())
    assert all(value["source_type"] == "ZEEK_CONN" for _, _, value in graph.edges(data=True))


def test_iot23_relationship_graph_ui_payload_contains_network_details(tmp_path):
    _, _, db, case = derived_events(tmp_path)
    graph, diagnostics = build_relationship_graph(db, case, return_diagnostics=True)
    assert diagnostics["case_id"] == case
    assert diagnostics["events"] == 10403
    assert diagnostics["source_types"] == {"ZEEK_CONN": 10403}
    assert diagnostics["nodes"] == 10 and diagnostics["edges"] == 9
    output = tmp_path / "relationship.html"
    generate_graph_html(graph, output)
    html = output.read_text(encoding="utf-8")
    assert "192.168.100.113" in html
    assert "178.128.185.250" in html
    assert "Destination port" in html
    assert "Evidence references" in html


def test_label_free_parser_does_not_expose_dataset_labels(tmp_path):
    _, events, _, _ = derived_events(tmp_path)
    assert all("label" not in json.loads(event["details_json"]) for event in events)


def test_real_iot23_capture_replays_full_snapshot(tmp_path):
    data = DATASET.read_bytes()
    db = tmp_path / "prooftrail.sqlite3"
    event_db = tmp_path / "events.sqlite3"
    ledger = tmp_path / "ledger.sqlite3"
    init_db(db)
    case = create_case(db, "IoT-23 capture")
    key = load_or_create_signing_key(tmp_path / "key.pem", "test-password-123")
    foundation = Foundation(db, tmp_path / "vault", ledger, event_db)
    started = time.perf_counter()
    identity = foundation.register(case, DATASET.name, data, "analyst1", "IoT-23 external", lambda: key,
                                    str(uuid.uuid4()), digest(data))
    assert foundation.ingest(case, identity, "ZEEK_CONN") == 10403
    snapshot = capture(foundation, case, bounded=True)
    assert len(snapshot["snapshot"]) == 10403
    assert time.perf_counter() - started < 10


def test_two_large_zeek_acquisitions_remain_within_bounded_case_snapshot(tmp_path):
    data = DATASET.read_bytes()
    case = create_case(tmp_path / "prooftrail.sqlite3", "Two IoT-23 acquisitions")
    sources = []
    for suffix in ("A", "B"):
        evidence = "EV-" + suffix * 32
        manifest = {"case_id": case, "evidence_id": evidence, "filename": DATASET.name,
                    "sha256": digest(data), "size_bytes": len(data),
                    "action": "EVIDENCE_REGISTERED"}
        sources.append({"registration": manifest,
                        "recipe": {"parser": "zeek-conn-v2", "source_type": "ZEEK_CONN",
                                   "timezone": None, "options": {}},
                        "bytes_base64": base64.b64encode(data).decode()})
    events = rebuild(case, sources, bounded=True)
    assert len(events) == 20806
