from ai_assistant.profiling import profile
from reports.dual_model_report import assemble, markdown, machine_json


def test_dual_report_preserves_provenance_and_verification_boundary(tmp_path):
    report = assemble(case_id="case", objective="objective", inventory=[{"sha256": "x"}],
                      profile=profile([{"event_id": "e", "source_type": "UPI", "event_type": "TRANSFER",
                                        "event_time_utc": "2025-01-01T00:00:00Z", "actor": "a", "target": "b"}]),
                      analyses=[{"model": "Gemma", "claims": [{"claim": "c", "verdict": "INSUFFICIENT"}]}],
                      selected=[{"claim": "c", "verdict": "INSUFFICIENT"}], notes="review")
    assert "verification_boundary" in report
    assert "Gemma" in markdown(report)
    path = tmp_path / "report.json"
    path.write_bytes(machine_json(report))
    assert path.read_bytes()
