"""Evidence-bound academic FSL-style examination report generation."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

from graphs.relationship_graph import build_relationship_graph
from reports.bound_proof import canonical, digest


STATUS = ("Draft", "Under Review", "Examiner Approved")


def _text(value, fallback="Not provided"):
    value = str(value or "").strip()
    return value or fallback


def _snapshot_hash(events):
    return digest(canonical(events))


def build_report(*, case_id, case_name, evidence, events, operations, metadata=None,
                 requisition=(), selected_sections=None, investigation=None,
                 graph=None, analyst=None, status="Draft", reviewer_notes=""):
    """Build a deterministic, source-bound report model.

    No values are inferred from absent metadata.  ``investigation`` is accepted
    only as a disclosed, previously accepted result and never supplies facts
    outside the frozen event set.
    """
    metadata = dict(metadata or {})
    by_source = Counter(e.get("source_type", "UNKNOWN") for e in events)
    timestamps = [e.get("event_time_utc") for e in events if e.get("event_time_utc")]
    report_number = _text(metadata.get("report_number"), f"PT-FSL-{case_id[:8].upper()}")
    generated = datetime.now(timezone.utc).isoformat()
    snapshot = _snapshot_hash(events)
    graph = graph or {"nodes": 0, "edges": 0, "edge_details": []}
    sections = selected_sections or list("ABCDEFGHIJKLMNOPQRS")
    available = {"A","B","C","D","E","F","G","H","I","J","K","L","M","N","O","P","Q","R","S"}
    sections = [s for s in sections if s in available]
    model_disclosure = "No AI narrative was used; this report was generated deterministically from the frozen case snapshot."
    if investigation:
        model_disclosure = "A prior investigation result was included as an explicitly disclosed, examiner-reviewable interpretation; deterministic observations remain authoritative."
    return {
        "schema": "prooftrail.fsl-examination.v1",
        "report_number": report_number,
        "status": status if status in STATUS else "Draft",
        "generated_utc": generated,
        "case": {"id": case_id, "name": _text(case_name), "snapshot_sha256": snapshot},
        "metadata": {key: _text(metadata.get(key)) for key in (
            "institution", "department", "registration_number", "crime_number", "police_station",
            "requesting_authority", "investigating_officer", "forwarding_letter", "examiner_name",
            "examiner_designation", "reviewer_name", "examination_start", "examination_completion",
            "dispatch_details")},
        "analyst": _text(analyst),
        "requisition": [str(q).strip() for q in requisition if str(q).strip()],
        "sections": sections,
        "evidence": [dict(item) for item in evidence],
        "operations": [dict(item) for item in operations],
        "events": [dict(event) for event in events],
        "statistics": {"events": len(events), "sources": dict(sorted(by_source.items())),
                       "first_timestamp": min(timestamps) if timestamps else "Not recorded",
                       "last_timestamp": max(timestamps) if timestamps else "Not recorded"},
        "graph": graph,
        "investigation_disclosure": model_disclosure,
        "reviewer_notes": reviewer_notes,
        "approval": {"approved": status == "Examiner Approved", "approved_by": _text(analyst) if status == "Examiner Approved" else "Not approved"},
        "limitations": [
            "This is a ProofTrail academic/research examination report requiring examiner review.",
            "A matching SHA-256 establishes consistency with registered bytes, not authenticity or completeness.",
            "Correlation does not establish causation, intent, attribution, criminal liability or successful compromise.",
            "Model input, if any, was bounded; AI-assisted interpretations are not deterministic findings.",
        ],
    }


def _paragraphs(report):
    s = report["statistics"]
    return [
        ("A. Report identification", f"ProofTrail academic/research digital forensic examination report {report['report_number']}. Case {report['case']['name']} ({report['case']['id']}) was examined against frozen snapshot SHA-256 {report['case']['snapshot_sha256']}. Status: {report['status']}.") ,
        ("B. From, To and Reference", f"Examiner: {report['metadata']['examiner_name']} ({report['metadata']['examiner_designation']}). Requesting authority: {report['metadata']['requesting_authority']}. Reference: {report['metadata']['forwarding_letter']}.") ,
        ("C. Receipt of articles and digital evidence", "The articles listed below were admitted to ProofTrail through its recorded registration workflow. This report does not assert physical packaging, seals or external authenticity unless those facts were recorded in the case data."),
        ("E. Purpose of examination", "The examination purpose is limited to the requisitions recorded below and to observations reproducible from the admitted evidence and frozen snapshot."),
        ("F. Duration of examination", f"The evidence records cover {s['first_timestamp']} through {s['last_timestamp']}. This historical coverage is distinct from examiner processing time; recorded examination dates are {report['metadata']['examination_start']} to {report['metadata']['examination_completion']}.") ,
        ("H. Tools and examination methodology", "ProofTrail registration and SHA-256 verification, evidence-specific deterministic parsers, normalized event storage, dataset profiling, bounded retrieval, typed verification, independent proof replay and offline relationship analysis were used where present in the case. Local model use is disclosed separately and was not assumed."),
        ("I. Integrity verification", f"The report is bound to snapshot SHA-256 {report['case']['snapshot_sha256']}. Each evidence item retains its registered SHA-256 and source provenance. Hash agreement establishes consistency with registered bytes; it does not establish authenticity or completeness."),
        ("J. Detailed observations", f"The frozen case contains {s['events']:,} normalized records across {len(s['sources'])} source profiles: " + ", ".join(f"{k} ({v:,})" for k,v in s['sources'].items()) + ". Observations below are source-bound and should be read with their evidence references."),
        ("L. Relationship and correlation analysis", f"The recorded relationship graph contains {report['graph']['nodes']} nodes and {report['graph']['edges']} directed edges. These edges represent recorded relationships only and do not establish causation or intent."),
        ("N. Opinion", "No examiner-approved opinion is asserted by default. Any proposed interpretation remains a draft until an authenticated examiner reviews and approves it."),
        ("O. Reasons for opinion", "Where an opinion is later proposed, its reasoning must identify supporting observations, methods, contradictions, alternatives and limitations. This report does not convert an AI interpretation into a forensic conclusion."),
        ("P. Limitations of examination", " ".join(report["limitations"])),
        ("R. Examiner authorization and review", f"Examiner: {report['metadata']['examiner_name']}. Reviewer: {report['metadata']['reviewer_name']}. Approval status: {report['status']}. Signature placeholder: ____________________."),
        ("S. Notes and dispatch information", f"Results relate only to the evidence examined. Dispatch details: {report['metadata']['dispatch_details']}. {report['investigation_disclosure']}"),
    ]


def render_markdown(report):
    lines = [f"# ProofTrail FSL Examination Report — {report['report_number']}", "",
             "**Academic/research document — examiner review required; not an official Karnataka FSL template.**", ""]
    for heading, body in _paragraphs(report):
        lines += [f"## {heading}", "", body, ""]
    lines += ["## D. Materials examined", "", "| # | Evidence ID | Filename | Type | Size | SHA-256 | Status |", "|---:|---|---|---|---:|---|---|"]
    for i, item in enumerate(report["evidence"], 1):
        lines.append(f"| {i} | {item.get('evidence_id','Not provided')} | {item.get('filename','Not provided')} | {item.get('source_type','Not provided')} | {item.get('size_bytes','Not provided')} | {item.get('sha256','Not provided')} | {item.get('ingestion','Not recorded')} |")
    lines += ["", "## G. Chain of custody and preservation", "", "Recorded custody and acquisition operations:", ""]
    lines += [f"- {op.get('action', op.get('operation','Recorded action'))}: {op.get('timestamp_utc', op.get('created_utc','Not recorded'))}" for op in report["operations"]] or ["- No custody entries were available."]
    lines += ["", "## K. Chronological reconstruction", "", f"{report['statistics']['events']:,} events are preserved in the frozen snapshot. Equal or overlapping timestamps do not establish strict order.", ""]
    events = report.get("_events", report.get("events", []))
    lines += [f"- {e.get('event_time_utc','Not recorded')} | {e.get('source_type','UNKNOWN')} | {e.get('event_type','EVENT')} | event {e.get('event_id','UNKNOWN')} | evidence {e.get('source_evidence_id','Not provided')}" for e in events[:500]]
    lines += ["", "## Q. Enclosures and annexures", "", "Annexures are included only for data available in the frozen report model: evidence inventory, SHA-256 values, custody operations, bounded event timeline, dataset statistics, relationship graph summary, evidence references and model disclosure.", "", "## Examination requisition", ""]
    lines += [f"- {q}" for q in report["requisition"]] or ["- Not provided."]
    return "\n".join(lines)


def render_json(report, events=()):
    value = dict(report)
    value["events"] = list(events or report.get("events", ()))
    return json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2).encode()


def render_pdf(report, events=()):
    report = dict(report, _events=list(events or report.get("events", ())))
    out = io.BytesIO()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="FSLTitle", parent=styles["Title"], textColor=colors.HexColor("#17365D"), fontSize=18, leading=22))
    styles.add(ParagraphStyle(name="FSLBody", parent=styles["BodyText"], fontSize=9, leading=12, spaceAfter=7))
    doc = SimpleDocTemplate(out, pagesize=A4, rightMargin=17*mm, leftMargin=17*mm, topMargin=18*mm, bottomMargin=16*mm, title=report["report_number"])
    story = [Paragraph(escape("ProofTrail FSL Examination Report"), styles["FSLTitle"]), Paragraph(escape("Academic/research document — examiner review required"), styles["FSLBody"])]
    for heading, body in _paragraphs(report):
        story += [Paragraph(escape(heading), styles["Heading2"]), Paragraph(escape(body), styles["FSLBody"])]
    story += [PageBreak(), Paragraph("D. Materials examined", styles["Heading2"])]
    data = [["#", "Evidence ID", "Filename", "Type", "Size", "SHA-256"]]
    for i, item in enumerate(report["evidence"], 1):
        data.append([str(i), _text(item.get("evidence_id")), _text(item.get("filename")), _text(item.get("source_type")), _text(item.get("size_bytes")), _text(item.get("sha256"))])
    table = Table(data, repeatRows=1, colWidths=[8*mm, 28*mm, 32*mm, 22*mm, 18*mm, 60*mm])
    table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#17365D")), ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("FONTSIZE", (0,0), (-1,-1), 6.5), ("GRID", (0,0), (-1,-1), .25, colors.grey), ("VALIGN", (0,0), (-1,-1), "TOP")]))
    story += [table, Spacer(1, 8), Paragraph("K. Chronological reconstruction and graph annexure", styles["Heading2"]), Paragraph(escape(f"{len(events):,} events are bound to the snapshot. Graph: {report['graph']['nodes']} nodes and {report['graph']['edges']} directed edges."), styles["FSLBody"])]
    doc.build(story)
    return out.getvalue()


def render_docx(report, events=()):
    """Write a dependency-free minimal editable DOCX package."""
    body = [f"<w:p><w:r><w:t>ProofTrail FSL Examination Report — {escape(report['report_number'])}</w:t></w:r></w:p>"]
    for heading, text in _paragraphs(dict(report, _events=list(events))):
        body.append(f"<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>{escape(heading)}</w:t></w:r></w:p>")
        body.append(f"<w:p><w:r><w:t>{escape(text)}</w:t></w:r></w:p>")
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                + "".join(body) + '<w:sectPr/></w:body></w:document>')
    content_types = '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
    rels = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types); z.writestr("_rels/.rels", rels); z.writestr("word/document.xml", document)
    return out.getvalue()


def manifest(report, markdown, pdf, docx, data):
    return {"report_number": report["report_number"], "case_id": report["case"]["id"],
            "snapshot_sha256": report["case"]["snapshot_sha256"],
            "report_sha256": digest(markdown.encode("utf-8")),
            "pdf_sha256": digest(pdf), "docx_sha256": digest(docx),
            "json_sha256": digest(data)}
