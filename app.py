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

from reports.proof_engine import create_proof, replay_proof

from graphs.relationship_graph import build_relationship_graph, generate_graph_html

import streamlit.components.v1 as components

from verify.claim_verifier import (
    verify_transfer,
    verify_call,
    verify_event_order,
)

from pathlib import Path
import hashlib
import tempfile

import streamlit as st
from ai_assistant.assistant import investigate
from vault.blockchain_ledger import (
    init_blockchain_db,
    create_block,
    verify_blockchain,
)
from vault.signing_identity import load_or_create_signing_key

from vault.evidence_vault import (
    init_db,
    store_evidence,
    list_evidence,
    verify_evidence,
)

from ingestors.csv_ingestors import (
    ingest_cdr,
    ingest_upi,
    ingest_chat,
    ingest_syslog,
)

from ingestors.event_store import (
    init_event_db,
    save_events,
    get_events,
)

ROOT = Path(__file__).parent
DB_PATH = ROOT / "prooftrail.sqlite3"
EVENT_DB_PATH = ROOT / "events.sqlite3"
VAULT_DIR = ROOT / "vault"
BLOCKCHAIN_DB_PATH = ROOT / "prooftrail_blockchain.sqlite3"
SIGNING_KEY_PATH = VAULT_DIR / "keys" / "prooftrail_ed25519.pem"

INGEST_FUNCTIONS = {
    "CDR": ingest_cdr,
    "UPI": ingest_upi,
    "CHAT": ingest_chat,
    "SYSLOG": ingest_syslog,
}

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

    if st.button(
        "Store evidence",
        type="primary",
        disabled=(uploaded is None or not case_id),
    ):
        try:
            result = store_evidence(
                db_path=DB_PATH,
                vault_dir=VAULT_DIR,
                case_id=case_id,
                filename=uploaded.name,
                content=uploaded.getvalue(),
                received_by=received_by,
                description=description,
            )
            try:
                signing_password = st.secrets["prooftrail_key_password"]

                signing_key = load_or_create_signing_key(
                    SIGNING_KEY_PATH,
                    signing_password,
                )

                registration_record = {
                    "action": "EVIDENCE_REGISTERED",
                    "case_id": case_id,
                    "evidence_id": result["evidence_id"],
                    "filename": uploaded.name,
                    "sha256": result["sha256"],
                    "received_by": received_by,
                    "description": description,
                    "registered_at_utc": datetime.now(timezone.utc).isoformat(),
                }

                block = create_block(
                    db_path=BLOCKCHAIN_DB_PATH,
                    records=[registration_record],
                    actor=received_by,
                    private_key=signing_key,
                )

                st.success(
                    f"Blockchain registration successful: {block['block_id']}"
                )

            except Exception as blockchain_error:
                st.error(
                    "Evidence was stored, but blockchain registration failed. "
                    "Do not treat this evidence as blockchain-registered."
                )
                st.error(str(blockchain_error))
            st.success("Evidence stored.")
            st.code(result["sha256"], language="text")
            st.write(f"Evidence ID: `{result['evidence_id']}`")
            st.write(f"Stored at: `{result['stored_path']}`")

        except Exception as exc:
            st.error(f"Could not store evidence: {exc}")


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

    if st.button(
        "Import into timeline",
        type="primary",
        disabled=(timeline_file is None or not case_id),
    ):
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_path = Path(temp_dir) / "input.csv"
                temp_path.write_bytes(timeline_file.getvalue())

                ingest_function = INGEST_FUNCTIONS[source_type]

                # Parse the CSV before storing it.
                events = ingest_function(temp_path, case_id)

                if not events:
                    st.warning("The CSV contains no event records.")

                else:
                    # Preserve the original file in the evidence vault.
                    evidence_result = store_evidence(
                        db_path=DB_PATH,
                        vault_dir=VAULT_DIR,
                        case_id=case_id,
                        filename=timeline_file.name,
                        content=timeline_file.getvalue(),
                        received_by=timeline_received_by,
                        description=timeline_description,
                    )

                    evidence_id = evidence_result["evidence_id"]

                    # Link each event to its original evidence record.
                    for event in events:
                        event["source_filename"] = timeline_file.name
                        event["source_evidence_id"] = evidence_id

                        unique_value = (
                            f"{evidence_id}|{event['event_id']}"
                        ).encode("utf-8")

                        event["event_id"] = hashlib.sha256(
                            unique_value
                        ).hexdigest()[:20].upper()

                    saved_count = save_events(
                        EVENT_DB_PATH,
                        events,
                    )

                    st.success(
                        f"Imported {saved_count} events successfully."
                    )

                    st.write(
                        f"Evidence ID: `{evidence_id}`"
                    )

                    st.write(
                        f"Original file SHA-256: "
                        f"`{evidence_result['sha256']}`"
                    )

        except Exception as exc:
            st.error(f"Timeline import failed: {exc}")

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

with tab_claims:
    st.subheader("Verify an investigation claim")

    st.write(
        "Check claims against stored events. "
        "Every result includes traceable supporting records."
    )

    claim_type = st.selectbox(
        "Select claim type",
        [
            "UPI Transfer",
            "Phone Call",
            "Event Chronology",
        ],
    )

    result = None

    if claim_type == "UPI Transfer":
        st.markdown("#### Transfer claim")

        sender = st.text_input(
            "Sender",
            value="person_a@upi",
        )

        receiver = st.text_input(
            "Receiver",
            value="account_x@upi",
        )

        amount = st.number_input(
            "Transfer amount",
            min_value=0.01,
            value=20000.0,
            step=500.0,
        )

        if st.button("Verify transfer claim"):
            result = verify_transfer(
                EVENT_DB_PATH,
                case_id,
                sender,
                receiver,
                amount,
            )

    elif claim_type == "Phone Call":
        st.markdown("#### Call claim")

        party_a = st.text_input(
            "First phone number",
            value="+919800000001",
        )

        party_b = st.text_input(
            "Second phone number",
            value="+919800000002",
        )

        if st.button("Verify call claim"):
            result = verify_call(
                EVENT_DB_PATH,
                case_id,
                party_a,
                party_b,
            )

    elif claim_type == "Event Chronology":
        st.markdown("#### Chronology claim")

        events = get_events(EVENT_DB_PATH, case_id)

        if len(events) < 2:
            st.info("At least two events are required.")
        else:
            event_options = {
                (
                    f"{e['event_id']} | "
                    f"{e['event_time_utc']} | "
                    f"{e['source_type']} | "
                    f"{e['event_type']}"
                ): e["event_id"]
                for e in events
            }

            labels = list(event_options.keys())

            first_label = st.selectbox(
                "Event that should happen first",
                labels,
                key="first_event",
            )

            second_label = st.selectbox(
                "Event that should happen second",
                labels,
                index=1,
                key="second_event",
            )

            if st.button("Verify event order"):
                result = verify_event_order(
                    EVENT_DB_PATH,
                    case_id,
                    event_options[first_label],
                    event_options[second_label],
                )

    # Display verification results
    if result is not None:
        st.divider()
        st.subheader("Verification result")

        if result["status"] == "VERIFIED":
            st.success("VERIFIED")

        elif result["status"] == "REFUTED":
            st.error("REFUTED")

        else:
            st.warning("INSUFFICIENT")

        st.write(result["message"])

        if result["supporting_events"]:
            st.markdown("#### Supporting evidence")

            st.dataframe(
                result["supporting_events"],
                width="stretch",
                hide_index=True,
            )

        if result["warnings"]:
            st.markdown("#### Warnings")

            for warning in result["warnings"]:
                st.warning(warning)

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
    st.subheader("Proof Generation & Replay")

    st.write(
        "Generate a reproducible proof record for an investigation "
        "claim and replay it to verify its integrity."
    )

    proof_claim_type = st.selectbox(
        "Select claim type",
        ["UPI Transfer", "Phone Call", "Event Chronology"],
        key="proof_claim_type",
    )

    proof_claim = None

    if proof_claim_type == "UPI Transfer":
        st.markdown("#### Transfer claim")

        proof_sender = st.text_input(
            "Sender UPI ID",
            value="person_a@upi",
            key="proof_sender",
        )

        proof_receiver = st.text_input(
            "Receiver UPI ID",
            value="account_x@upi",
            key="proof_receiver",
        )

        proof_amount = st.number_input(
            "Transfer amount (₹)",
            min_value=0.01,
            value=20000.0,
            step=500.0,
            key="proof_amount",
        )

        proof_claim = {
            "type": "TRANSFER",
            "sender": proof_sender,
            "receiver": proof_receiver,
            "amount": proof_amount,
        }

    elif proof_claim_type == "Phone Call":
        st.markdown("#### Phone call claim")

        proof_party_a = st.text_input(
            "First phone number",
            value="+919800000001",
            key="proof_party_a",
        )

        proof_party_b = st.text_input(
            "Second phone number",
            value="+919800000002",
            key="proof_party_b",
        )

        proof_claim = {
            "type": "CALL",
            "party_a": proof_party_a,
            "party_b": proof_party_b,
        }

    elif proof_claim_type == "Event Chronology":
        st.markdown("#### Event chronology claim")

        proof_events = get_events(EVENT_DB_PATH, case_id)

        if len(proof_events) < 2:
            st.warning(
                "At least two events are required for chronology verification."
            )
        else:
            proof_event_options = {
                (
                    f"{event['event_id']} | "
                    f"{event['event_time_utc']} | "
                    f"{event['source_type']} | "
                    f"{event['event_type']}"
                ): event["event_id"]
                for event in proof_events
            }

            proof_labels = list(proof_event_options.keys())

            proof_first = st.selectbox(
                "Event that should happen first",
                proof_labels,
                key="proof_first_event",
            )

            proof_second = st.selectbox(
                "Event that should happen second",
                proof_labels,
                index=1,
                key="proof_second_event",
            )

            proof_claim = {
                "type": "EVENT_ORDER",
                "first_event_id": proof_event_options[proof_first],
                "second_event_id": proof_event_options[proof_second],
            }

    st.divider()

    if st.button(
        "Generate Proof",
        type="primary",
        disabled=not case_id or proof_claim is None,
        key="generate_proof",
    ):
        try:
            proof, proof_path = create_proof(
                EVENT_DB_PATH,
                REPORTS_DIR,
                case_id,
                proof_claim,
            )

            st.session_state["proof_path"] = str(proof_path)

            st.success("Proof record generated successfully.")

            st.write("Proof ID:", proof["proof_id"])
            st.write("Claim verdict:", proof["result"]["status"])

            st.markdown("**Proof SHA-256**")
            st.code(proof["proof_sha256"])

            st.markdown("**Event snapshot SHA-256**")
            st.code(proof["event_snapshot_sha256"])

            st.download_button(
                "Download proof JSON",
                data=proof_path.read_text(encoding="utf-8"),
                file_name=proof_path.name,
                mime="application/json",
                key="download_proof",
            )

        except Exception as exc:
            st.error(f"Proof generation failed: {exc}")

    st.divider()
    st.subheader("Replay generated proof")

    saved_proof_path = st.session_state.get("proof_path")

    if saved_proof_path:
        st.write(f"Selected proof: `{Path(saved_proof_path).name}`")

        if st.button("Replay Proof", key="replay_proof"):
            try:
                replay_result = replay_proof(
                    EVENT_DB_PATH,
                    saved_proof_path, case_id,
                )

                st.markdown("### Replay verification results")

                checks = {
                    "Proof integrity": replay_result["proof_integrity"],
                    "Event data unchanged": replay_result["event_data_unchanged"],
                    "Same verdict": replay_result["same_verdict"],
                    "Same supporting events": replay_result["same_supporting_events"],
                }

                for check_name, passed in checks.items():
                    if passed:
                        st.success(f"{check_name}: PASSED")
                    else:
                        st.error(f"{check_name}: FAILED")

                st.write(
                    "Original verdict:",
                    replay_result["original_verdict"],
                )

                st.write(
                    "Replay verdict:",
                    replay_result["replay_verdict"],
                )

                st.markdown("**Stored event snapshot hash**")
                st.code(replay_result["stored_event_snapshot_sha256"])

                st.markdown("**Current event snapshot hash**")
                st.code(replay_result["current_event_snapshot_sha256"])

                if replay_result["replay_matches"]:
                    st.success(
                        "REPLAY MATCHES — all verification checks passed."
                    )
                else:
                    st.error(
                        "REPLAY MISMATCH — one or more checks failed."
                    )

            except Exception as exc:
                st.error(f"Proof replay failed: {exc}")

    else:
        st.info("Generate a proof first. Then you can replay it here.")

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
