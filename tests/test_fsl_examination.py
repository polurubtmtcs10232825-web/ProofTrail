import json

from reports.fsl_examination import build_report, render_docx, render_json, render_markdown, render_pdf


def sample_report():
    events = [{"event_id": "e1", "case_id": "case", "source_type": "ZEEK_CONN",
               "event_type": "NETWORK_CONNECTION", "event_time_utc": "2025-01-01T00:00:00Z",
               "source_evidence_id": "EV-" + "A" * 32, "actor": "192.0.2.1", "target": "198.51.100.1",
               "details_json": "{}"}]
    return build_report(case_id="case", case_name="Demo", evidence=[{
        "evidence_id": "EV-" + "A" * 32, "filename": "conn.log", "source_type": "ZEEK_CONN",
        "size_bytes": 12, "sha256": "a" * 64, "ingestion": "COMPLETE"}], events=events,
        operations=[], metadata={"report_number": "R-1"}, graph={"nodes": 2, "edges": 1, "edge_details": []})


def test_fsl_report_is_snapshot_bound_and_discloses_research_status():
    report = sample_report()
    assert report["case"]["snapshot_sha256"]
    assert "academic/research" in render_markdown(report).lower()
    assert report["statistics"]["events"] == 1


def test_fsl_report_exports_pdf_docx_and_json():
    report = sample_report()
    assert render_pdf(report).startswith(b"%PDF")
    assert render_docx(report).startswith(b"PK")
    data = render_json(report)
    assert json.loads(data)["schema"] == "prooftrail.fsl-examination.v1"
