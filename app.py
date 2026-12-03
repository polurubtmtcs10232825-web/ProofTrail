from case_registry import create_case, list_cases
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)
from xml.sax.saxutils import escape
import json
from datetime import datetime, timezone

from reports.proof_engine import export_bundle, freeze, replay_proof

from graphs.relationship_graph import build_relationship_graph, generate_graph_html

import streamlit.components.v1 as components

from pathlib import Path
import uuid
from vault.registration import Foundation
import tempfile

import streamlit as st
from ai_assistant.assistant import investigate
from vault.blockchain_ledger import (
    init_blockchain_db,
)
from vault.signing_identity import load_or_create_signing_key

from vault.evidence_vault import (
    init_db,
    list_evidence,
    verify_evidence,
)

from ingestors.event_store import (
    init_event_db,
    get_events,
)

ROOT = Path(__file__).parent
DB_PATH = ROOT / "prooftrail.sqlite3"
EVENT_DB_PATH = ROOT / "events.sqlite3"
VAULT_DIR = ROOT / "vault"
BLOCKCHAIN_DB_PATH = ROOT / "prooftrail_blockchain.sqlite3"
SIGNING_KEY_PATH = VAULT_DIR / "keys" / "prooftrail_ed25519.pem"

def create_pdf_report(report_text):
    """Convert the generated Markdown report into a formatted PDF."""

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="ProofTrail Investigation Report",
        author="ProofTrail",
    )

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="ReportTitle",
        parent=styles["Title"],
        fontSize=20,
        leading=25,
        textColor=colors.HexColor("#17365D"),
        spaceAfter=16,
    ))

    styles.add(ParagraphStyle(
        name="SectionHeading",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#17365D"),
        spaceBefore=12,
        spaceAfter=7,
    ))

    styles.add(ParagraphStyle(
        name="SmallText",
        parent=styles["BodyText"],
        fontSize=8,
        leading=11,
        spaceAfter=4,
        wordWrap="CJK",
    ))

    story = []

    for line in report_text.splitlines():

        line = line.strip()

        if not line:
            story.append(Spacer(1, 4))
            continue

        if line == "---":
            story.append(HRFlowable(
                width="100%",
                thickness=0.7,
                color=colors.grey,
                spaceBefore=5,
                spaceAfter=8,
            ))
            continue

        if line.startswith("# "):
            story.append(Paragraph(
                escape(line[2:]),
                styles["ReportTitle"],
            ))

        elif line.startswith("## "):
            story.append(Paragraph(
                escape(line[3:]),
                styles["SectionHeading"],
            ))

        elif line.startswith("### ") or line.startswith("#### "):
            heading = line.lstrip("# ").strip()
            story.append(Paragraph(
                f"<b>{escape(heading)}</b>",
                styles["BodyText"],
            ))

        elif line.startswith("- "):
            content = escape(line[2:])
            story.append(Paragraph(
                f"&bull; {content}",
                styles["SmallText"],
            ))

        else:
            story.append(Paragraph(
                escape(line),
                styles["SmallText"],
            ))

    def add_page_number(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(
            18 * mm,
            10 * mm,
            "ProofTrail | Digital Forensic Investigation",
        )
        canvas.drawRightString(
            A4[0] - 18 * mm,
            10 * mm,
            f"Page {doc.page}",
        )
        canvas.restoreState()

    document.build(
        story,
        onFirstPage=add_page_number,
        onLaterPages=add_page_number,
    )

    buffer.seek(0)
    return buffer.getvalue()

st.set_page_config(
    page_title="ProofTrail",
    page_icon="P",
    layout="wide",
)

init_db(DB_PATH)
init_event_db(EVENT_DB_PATH)
init_blockchain_db(BLOCKCHAIN_DB_PATH)

st.title("ProofTrail")
st.caption("AI-assisted digital forensics — evidence intake and timeline MVP")

with st.sidebar:
    st.header("Case")
    name = st.text_input("New case name")
    if st.button("Create case", disabled=not name.strip()):
        st.session_state["selected_case"] = create_case(DB_PATH, name)
    cases = list_cases(DB_PATH)
    if not cases:
        st.info("Create a case to begin.")
        st.stop()
    case_id = st.selectbox("Case", list(cases), key="selected_case",
                           format_func=lambda key: f"{cases[key]} ({key})")
    if st.session_state.get("active_case") != case_id:
        st.session_state.pop("proof_path", None)
        st.session_state.pop("case_report_text", None)
        st.session_state["active_case"] = case_id
    st.caption("Use fictional evidence while developing.")
tab_upload, tab_evidence, tab_verify, tab_timeline, tab_claims, tab_ai, tab_proof, tab_report, tab_graph = st.tabs(
    [
        "Upload evidence",
        "Evidence register",
        "Verify integrity",
        "Event timeline",
        "Claim Verifier",
        "AI Investigation Assistant",
        "Proof Generation & Replay",
        "Investigation Report",
        "Relationship Graph",
    ]
)





# --------------------------------------------------
# TAB 1: EVIDENCE UPLOAD
# --------------------------------------------------

foundation = Foundation(DB_PATH, VAULT_DIR, BLOCKCHAIN_DB_PATH, EVENT_DB_PATH)


def signing_key():
    return load_or_create_signing_key(SIGNING_KEY_PATH, st.secrets["prooftrail_key_password"])


def acquisition_fields(prefix, case):
    widget = f"{prefix}_{case}_operation"
    new = st.button("Start separate acquisition", key=widget + "_new")
    if widget not in st.session_state or new:
        st.session_state[widget] = str(uuid.uuid4())
    operation = st.text_input("Acquisition operation UUID (reuse for retry)", key=widget)
    expected = st.text_input("Optional acquisition SHA-256", key=widget + "_hash")
    return operation, expected


def register_upload(upload, examiner, description, operation, expected):
    return foundation.register(case_id, upload.name, upload.getvalue(), examiner,
                               description, signing_key, operation, expected)


with tab_upload:
    st.subheader("Add an evidence file")

    uploaded = st.file_uploader(
        "Choose a file",
        type=["csv", "txt", "json", "log"],
        help="Use fictional evidence files while developing.",
    )

    received_by = st.text_input(
        "Received by",
        value="Examiner 1",
    )

    description = st.text_input(
        "Description",
        value="Test evidence item",
    )

    upload_op, upload_hash = acquisition_fields("upload", case_id)
    if uploaded and st.button("Store evidence", type="primary"):
        try:
            evidence_id = register_upload(uploaded, received_by, description, upload_op, upload_hash)
            st.success(f"Custody registered: {evidence_id}")
        except Exception as exc:
            st.error(f"Registration incomplete: {exc}")


# --------------------------------------------------
# TAB 2: EVIDENCE REGISTER
# --------------------------------------------------

with tab_evidence:
    st.subheader("Evidence register")

    rows = list_evidence(
        DB_PATH,
        case_id,
    )

    if not rows:
        st.warning("No evidence registered yet.")

    else:
        st.dataframe(
            [
                {
                    "Evidence ID": r["evidence_id"],
                    "Case ID": r["case_id"],
                    "Filename": r["filename"],
                    "Size (bytes)": r["size_bytes"],
                    "SHA-256": r["sha256"],
                    "Received by": r["received_by"],
                    "Received at (UTC)": r["received_at_utc"],
                    "Description": r["description"],
                }
                for r in rows
            ],
            width="stretch",
        )


# --------------------------------------------------
# TAB 3: VERIFY EVIDENCE INTEGRITY
# --------------------------------------------------

with tab_verify:
    st.subheader("Re-check stored evidence")

    rows = list_evidence(
        DB_PATH,
        case_id,
    )

    if not rows:
        st.info("Upload evidence first.")

    else:
        options = {
            f'{r["evidence_id"]} - {r["filename"]}': r["evidence_id"]
            for r in rows
        }

        selected_label = st.selectbox(
            "Select evidence",
            list(options),
        )

        if st.button("Verify SHA-256"):
            result = verify_evidence(
                DB_PATH,
                options[selected_label], case_id, VAULT_DIR,
            )

            if result["status"] == "UNCHANGED":
                st.success(
                    "UNCHANGED - current file hash matches the intake hash."
                )

            elif result["status"] == "MISSING":
                st.error(
                    "MISSING - stored evidence file cannot be found."
                )

            else:
                st.error(
                    "MODIFIED - current file hash does not match the intake hash."
                )

            st.write(
                "Intake hash:",
                result["expected_sha256"],
            )

            st.write(
                "Current hash:",
                result.get("actual_sha256", "Not available"),
            )


# --------------------------------------------------
# TAB 4: EVENT TIMELINE
# --------------------------------------------------

with tab_timeline:
    st.subheader("Import evidence into the event timeline")

    st.write(
        "Import a fictional CSV file. ProofTrail will preserve "
        "the original file in the evidence vault and extract "
        "its events into the timeline database."
    )

    source_type = st.selectbox(
        "Select CSV source type",
        ["CDR", "UPI", "CHAT", "SYSLOG"],
    )

    timeline_file = st.file_uploader(
        "Choose a CSV file for timeline ingestion",
        type=["csv"],
        key="timeline_upload",
    )

    timeline_received_by = st.text_input(
        "Received by",
        value="Examiner 1",
        key="timeline_received_by",
    )

    timeline_description = st.text_input(
        "Evidence description",
        value="CSV imported for timeline analysis",
        key="timeline_description",
    )

    timeline_op, timeline_hash = acquisition_fields("timeline", case_id)
    zone = st.text_input("Source timezone for timestamps without offset (IANA name)")
    if timeline_file and st.button("Register and import CSV", type="primary"):
        try:
            identity = register_upload(timeline_file, timeline_received_by, timeline_description,
                                       timeline_op, timeline_hash)
            count = foundation.ingest(case_id, identity, source_type, zone.strip() or None)
            st.success(f"Registered {identity}; verified and ingested {count} records.")
        except Exception as exc:
            st.error(f"Import incomplete: {exc}")
    operations = foundation.operations(case_id)
    if operations:
        st.dataframe([{k: op[k] for k in ("id", "state", "block_id", "ingestion")} for op in operations])
        chosen = st.selectbox("Existing acquisition", [op["id"] for op in operations])
        if st.button("Resume custody registration"):
            try:
                foundation.resume(case_id, chosen, signing_key)
                st.success("Custody registration verified.")
            except Exception as exc:
                st.error(f"Recovery required: {exc}")
        if st.button("Verify and ingest selected acquisition"):
            try:
                count = foundation.ingest(case_id, chosen, source_type, zone.strip() or None)
                st.success(f"Verified original bytes and ingested {count} records.")
            except Exception as exc:
                st.error(f"Ingestion incomplete: {exc}")

    st.divider()

    st.subheader("Chronological event timeline")

    if not case_id:
        st.warning("Enter a Case ID in the sidebar.")

    else:
        all_events = get_events(
            EVENT_DB_PATH,
            case_id,
        )

        if not all_events:
            st.info(
                "No timeline events found for this case. "
                "Import a CSV file above."
            )

        else:
            source_filter = st.selectbox(
                "Filter by source",
                ["ALL", "CDR", "UPI", "CHAT", "SYSLOG"],
            )

            if source_filter != "ALL":
                visible_events = [
                    event
                    for event in all_events
                    if event["source_type"] == source_filter
                ]
            else:
                visible_events = all_events

            st.metric(
                "Total events in case",
                len(all_events),
            )

            st.metric(
                "Events displayed",
                len(visible_events),
            )

            if visible_events:
                st.dataframe(
                    [
                        {
                            "Time (UTC)": event["event_time_utc"],
                            "Source": event["source_type"],
                            "Event": event["event_type"],
                            "Actor": event["actor"],
                            "Target": event["target"],
                            "Amount": event["amount"],
                            "Message": event["message"],
                            "Source file": event["source_filename"],
                            "Evidence ID": event["source_evidence_id"],
                        }
                        for event in visible_events
                    ],
                    width="stretch",
                    hide_index=True,
                )
            else:
                st.info("No events match this source filter.")


# --------------------------------------------------
# TAB 5: CLAIM VERIFIER
# --------------------------------------------------

def claim_form(prefix):
    def field(label, name, value=""):
        return st.text_input(label, value, key=f"{prefix}-{case_id}-{name}")

    def select(label, name, values):
        return st.selectbox(label, values, key=f"{prefix}-{case_id}-{name}")

    kind = select("Claim type", "kind", ["TRANSFER", "CALL_BEFORE", "TIME_ORDER"])
    uncertainty = field("Clock uncertainty in milliseconds (optional)", "skew").strip()
    options = {"clock_uncertainty_ms": (int(uncertainty) if uncertainty.isascii()
               and uncertainty.isdigit() and len(uncertainty) <= 8 else None)} if uncertainty else {}
    if kind == "TRANSFER":
        amount = field("Amount in paise", "amount", "2000000")
        claim = dict(type=kind, sender=field("Sender", "sender", "person_a@upi"),
                     receiver=field("Receiver", "receiver", "account_x@upi"),
                     amount_minor=int(amount) if amount.isascii() and amount.isdigit()
                     and len(amount) <= 17 else None, currency=field("Currency", "currency", "INR"),
                     status=select("Transfer status", "status", ["RECORDED", "SUCCESS", "FAILED"]))
        transaction = field("Exact transaction ID (optional)", "transaction").strip()
        if transaction:
            claim["transaction_id"] = transaction
    else:
        events = {e["event_id"]: e for e in get_events(EVENT_DB_PATH, case_id)}
        if not events:
            st.info("Import event records before selecting an event.")
            return None

        def event(label, name):
            return st.selectbox(label, list(events), key=f"{prefix}-{case_id}-{name}",
                                format_func=lambda key: f"{events[key]['event_type']} | "
                                f"{events[key]['event_time_utc']} | {key}")

        if kind == "TIME_ORDER":
            return dict(type=kind, first_event_id=event("First event", "first"),
                        second_event_id=event("Second event", "second"), **options)
        claim = dict(type=kind, party_a=field("Party A", "party-a", "+919800000001"),
                     party_b=field("Party B", "party-b", "+919800000002"),
                     direction=select("Call direction", "direction", ["EITHER", "A_TO_B"]),
                     anchor_event_id=event("Event the call should precede", "anchor"))
    exact = field("Exact event ID (optional)", "exact").strip()
    start = field("Window start with UTC offset (optional)", "start").strip()
    end = field("Window end with UTC offset (optional)", "end").strip()
    for key, value in (("event_id", exact), ("start", start), ("end", end)):
        if value:
            claim[key] = value
    return dict(claim, **options)


def show_decision(result):
    st.write(f"{result['status']} | {result['reason']}")
    for key, label in (("supporting_events", "Supporting records"),
                       ("contradictory_events", "Contradictory records")):
        if result[key]:
            st.write(label)
            st.dataframe(result[key], hide_index=True)
    for warning in result["warnings"]:
        st.warning(warning)


with tab_claims:
    st.subheader("Verify an investigation claim")
    claim = claim_form("verify")
    if st.button("Verify claim", disabled=claim is None):
        result, _ = freeze(foundation, case_id, claim)
        show_decision(result)


st.divider()

st.caption(
    "Prototype warning: SHA-256 integrity checks do not establish "
    "authenticity, legal admissibility, or the identity of a file's creator."
)



# --------------------------------------------------
# TAB 6: AI INVESTIGATION ASSISTANT
# --------------------------------------------------

with tab_ai:
    st.subheader("AI Investigation Assistant")
    selected_model = st.selectbox(
        "Choose AI model",
        options=["Local — Gemma 3 4B (Ollama)"],
        key="prooftrail_model_choice",
        help="Cloud and comparison providers will be added in a later step."
    )

    st.write(
        "Ask questions about the selected case. "
        "ProofTrail retrieves relevant records and uses "
        "Gemma 3 4B to generate an evidence-based summary."
    )

    question = st.text_area(
        "Enter your investigation question",
        placeholder="Example: Find UPI transfers involving 20000",
        key="ai_question"
    )

    if st.button(
        "Investigate",
        type="primary",
        disabled=not case_id or not question.strip()
    ):
        try:
            with st.spinner(
                "Searching evidence and consulting Gemma 3 4B..."
            ):
                ai_result = investigate(
                    question=question,
                    case_id=case_id,
                    limit=10
                )

            st.subheader("Investigation result")
            st.info(ai_result["message"])
            st.write("Status:", ai_result["status"])

            if ai_result["supporting_event_ids"]:

                st.markdown("### Supporting event IDs")

                for event_id in ai_result["supporting_event_ids"]:
                    st.code(event_id)

                st.markdown("### Matching evidence")

                st.dataframe(
                    [
                        {
                            "Event ID": event["event_id"],
                            "Time (UTC)": event["event_time_utc"],
                            "Source": event["source_type"],
                            "Event": event["event_type"],
                            "Actor": event["actor"],
                            "Target": event["target"],
                            "Amount": event["amount"],
                            "Message": event["message"],
                            "Relevance": event["relevance_score"]
                        }
                        for event in ai_result["events"]
                    ],
                    width="stretch",
                    hide_index=True
                )

                st.divider()
                st.markdown("### Gemma AI Investigation Summary")

                ai_summary = ai_result.get("ai_summary")

                if ai_summary and ai_summary["success"]:
                    st.markdown(ai_summary["summary"])

                    st.caption(
                        f"Generated using local Ollama model: "
                        f"{ai_summary['model']}"
                    )

                elif ai_summary:
                    st.warning(
                        "AI summary could not be generated. "
                        "The retrieved evidence is still available."
                    )
                    st.caption(f"Error: {ai_summary['error']}")

                else:
                    st.warning("No AI summary was returned.")

            else:
                st.warning(
                    "No matching evidence found. "
                    "This does not prove that the event did not occur."
                )

            st.caption(
                "AI-generated summaries are investigative aids. "
                "Verify all findings against the original evidence. "
                "A matching record does not independently prove "
                "that a real-world event occurred."
            )

        except Exception as exc:
            st.error(f"Investigation failed: {exc}")
VAULT_DIR = ROOT / "vault"
REPORTS_DIR = ROOT / "reports"


# --------------------------------------------------
# TAB 7: PROOF GENERATION & REPLAY
# --------------------------------------------------

with tab_proof:
    st.subheader("Independent proof bundle")
    st.caption("Bundles contain the original evidence for all completed case ingestions.")
    proof_claim = claim_form("proof")
    if st.button("Generate signed bundle", disabled=proof_claim is None):
        try:
            result, manifest = freeze(foundation, case_id, proof_claim)
            show_decision(result)
            if manifest is not None:
                REPORTS_DIR.mkdir(parents=True, exist_ok=True)
                path = REPORTS_DIR / f"{uuid.uuid4()}.ptbundle"
                fingerprint = export_bundle(path, manifest, signing_key())
                st.session_state["proof_path"] = (str(path), fingerprint)
        except Exception as exc:
            st.error(f"Bundle generation failed: {exc}")
    saved_bundle = st.session_state.get("proof_path")
    if isinstance(saved_bundle, tuple):
        path, fingerprint = saved_bundle
        st.caption("Manifest SHA-256 for separate trusted delivery")
        st.code(fingerprint)
        st.download_button("Download signed bundle", Path(path).read_bytes(),
                           file_name=Path(path).name, mime="application/json")
    with st.expander("Legacy proof replay · local snapshot assurance"):
        local_proofs = []
        for path in sorted(REPORTS_DIR.glob("*.json")):
            try:
                if json.loads(path.read_text(encoding="utf-8")).get("case_id") == case_id:
                    local_proofs.append(path)
            except (OSError, ValueError, AttributeError):
                continue
        legacy = st.selectbox("Legacy proof", local_proofs, format_func=lambda p: p.name,
                              key=f"legacy-{case_id}")
        if st.button("Replay against current local DB", disabled=legacy is None):
            try:
                st.json(replay_proof(EVENT_DB_PATH, legacy, case_id))
            except (OSError, ValueError, KeyError) as exc:
                st.error(f"Legacy replay failed: {exc}")

# --------------------------------------------------
# TAB 8: INVESTIGATION REPORT
# --------------------------------------------------

with tab_report:
    st.subheader("Investigation Case Report")

    st.write(
        "Generate a consolidated report from the evidence "
        "register, event timeline and saved proof records."
    )

    report_examiner = st.text_input(
        "Examiner name",
        value="Examiner 1",
        key="report_examiner",
    )

    report_title = st.text_input(
        "Report title",
        value="Digital Forensic Investigation Report",
        key="report_title",
    )

    if st.button(
        "Generate Investigation Report",
        type="primary",
        disabled=not case_id,
        key="generate_case_report",
    ):
        try:
            # Retrieve case data
            evidence_rows = list_evidence(DB_PATH, case_id)
            case_events = get_events(EVENT_DB_PATH, case_id)

            # Count events by source
            source_counts = {}
            for event in case_events:
                source = event["source_type"]
                source_counts[source] = source_counts.get(source, 0) + 1

            # Start report
            report_lines = [
                f"# {report_title}",
                "",
                f"**Case ID:** {case_id}",
                f"**Examiner:** {report_examiner}",
                f"**Report generated (UTC):** "
                f"{datetime.now(timezone.utc).isoformat()}",
                "",
                "---",
                "",
                "## 1. Case Overview",
                "",
                f"- Total registered evidence items: {len(evidence_rows)}",
                f"- Total timeline events: {len(case_events)}",
                "",
                "## 2. Evidence Register",
                "",
            ]

            if evidence_rows:
                for item in evidence_rows:
                    report_lines.extend([
                        f"### {item['filename']}",
                        f"- Evidence ID: {item['evidence_id']}",
                        f"- SHA-256: {item['sha256']}",
                        f"- Received by: {item['received_by']}",
                        f"- Received at (UTC): {item['received_at_utc']}",
                        f"- Description: {item['description']}",
                        "",
                    ])
            else:
                report_lines.append("No evidence registered for this case.\n")

            report_lines.extend([
                "## 3. Timeline Summary",
                "",
                f"Total events: {len(case_events)}",
                "",
                "### Events by source",
                "",
            ])

            if source_counts:
                for source, count in sorted(source_counts.items()):
                    report_lines.append(f"- {source}: {count}")
            else:
                report_lines.append("No timeline events found.")

            report_lines.extend([
                "",
                "### Event Records",
                "",
            ])

            for event in case_events:
                report_lines.extend([
                    f"#### Event ID: {event['event_id']}",
                    f"- Time (UTC): {event['event_time_utc']}",
                    f"- Source: {event['source_type']}",
                    f"- Event type: {event['event_type']}",
                    f"- Actor: {event['actor']}",
                    f"- Target: {event['target']}",
                    f"- Amount: {event['amount']}",
                    f"- Message: {event['message']}",
                    f"- Source evidence ID: {event['source_evidence_id']}",
                    "",
                ])

            # Include saved proof records for this case
            report_lines.extend([
                "## 4. Generated Proof Records",
                "",
            ])

            proof_files = sorted(REPORTS_DIR.glob("*.json")) if REPORTS_DIR.exists() else []
            case_proof_count = 0

            for proof_file in proof_files:
                try:
                    proof = json.loads(
                        proof_file.read_text(encoding="utf-8")
                    )

                    if proof.get("case_id") != case_id:
                        continue

                    case_proof_count += 1
                    result = proof.get("result", {})

                    report_lines.extend([
                        f"### Proof {case_proof_count}",
                        f"- Proof ID: {proof.get('proof_id')}",
                        f"- Created at (UTC): {proof.get('created_at_utc')}",
                        f"- Claim: `{json.dumps(proof.get('claim', {}), ensure_ascii=False)}`",
                        f"- Verdict: {result.get('status', 'Unknown')}",
                        f"- Proof SHA-256: {proof.get('proof_sha256')}",
                        f"- Event snapshot SHA-256: {proof.get('event_snapshot_sha256')}",
                        "- Supporting event IDs:",
                    ])

                    for supporting_event in result.get("supporting_events", []):
                        report_lines.append(
                            f"  - {supporting_event.get('event_id', 'Unknown')}"
                        )

                    report_lines.append("")

                except (OSError, json.JSONDecodeError) as proof_error:
                    report_lines.append(
                        f"- Could not read {proof_file.name}: {proof_error}"
                    )

            if case_proof_count == 0:
                report_lines.append("No saved proof records found for this case.\n")

            report_lines.extend([
                "## 5. Scope and Limitations",
                "",
                "- This report is generated from records currently stored in ProofTrail.",
                "- A matching record supports a claim within the available dataset; "
                "it does not independently establish that a real-world event occurred.",
                "- SHA-256 integrity checks do not establish evidence authenticity "
                "or legal admissibility.",
                "- AI-generated summaries, if produced separately, require "
                "independent examiner review.",
                "",
                "## 6. End of Report",
                "",
                "Generated by ProofTrail — AI-assisted digital forensics MVP.",
            ])

            report_text = "\n".join(report_lines)

            st.session_state["case_report_text"] = report_text

            st.success("Investigation report generated successfully.")

            st.metric("Evidence items", len(evidence_rows))
            st.metric("Timeline events", len(case_events))
            st.metric("Saved proof records", case_proof_count)

        except Exception as exc:
            st.error(f"Report generation failed: {exc}")

    # Show and download generated report
    if st.session_state.get("case_report_text"):
        st.divider()
        st.subheader("Generated Report Preview")

        st.markdown(st.session_state["case_report_text"])

        st.download_button(
            "Download Investigation Report",
            data=st.session_state["case_report_text"],
            file_name=f"{case_id}_investigation_report.md",
            mime="text/markdown",
            key="download_case_report",
        )
        pdf_data = create_pdf_report(
            st.session_state["case_report_text"]
        )

        st.download_button(
            "Download Investigation Report (PDF)",
            data=pdf_data,
            file_name=f"{case_id}_investigation_report.pdf",
            mime="application/pdf",
            key="download_case_report_pdf",
        )

# --------------------------------------------------
# TAB 9: EVIDENCE RELATIONSHIP GRAPH
# --------------------------------------------------

with tab_graph:
    st.subheader("Evidence Relationship Graph")
    st.write(
        "Explore relationships between entities extracted from the "
        "case timeline. Select a case in the sidebar to refresh the graph."
    )

    if not case_id:
        st.warning("Enter a Case ID in the sidebar.")
    else:
        try:
            relationship_graph = build_relationship_graph(
                EVENT_DB_PATH,
                case_id,
            )

            node_count = relationship_graph.number_of_nodes()
            edge_count = relationship_graph.number_of_edges()

            col1, col2 = st.columns(2)
            col1.metric("Entities (nodes)", node_count)
            col2.metric("Relationships (edges)", edge_count)

            if node_count == 0 or edge_count == 0:
                st.info(
                    "No relationships could be generated. "
                    "The timeline needs events containing both an actor and a target."
                )
            else:
                with tempfile.TemporaryDirectory() as temp_dir:
                    graph_path = Path(temp_dir) / "relationship_graph.html"
                    generate_graph_html(relationship_graph, graph_path)
                    graph_html = graph_path.read_text(encoding="utf-8")
                st.markdown(
                    """
                    **Relationship Legend**

                    🔵 CDR — Call Records

                    🟢 UPI — Financial Transactions

                    🟣 CHAT — Chat Records

                    🟠 SYSLOG — System Activity
                    """
                )

                components.html(
                    graph_html,
                    height=700,
                    scrolling=True,
                )

            st.caption(
                "Each directed connection represents an actor-to-target "
                "relationship found in a stored timeline event. Hover over "
                "a connection to inspect its event details."
            )

        except Exception as exc:
            st.error(f"Could not generate relationship graph: {exc}")
