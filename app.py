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

INGEST_FUNCTIONS = {
    "CDR": ingest_cdr,
    "UPI": ingest_upi,
    "CHAT": ingest_chat,
    "SYSLOG": ingest_syslog,
}

st.set_page_config(
    page_title="ProofTrail",
    page_icon="P",
    layout="wide",
)

init_db(DB_PATH)
init_event_db(EVENT_DB_PATH)

st.title("ProofTrail")
st.caption("AI-assisted digital forensics — evidence intake and timeline MVP")

with st.sidebar:
    st.header("Case")
    case_id = st.text_input("Case ID", value="CASE-001").strip()
    st.caption("Use fictional evidence while developing.")

tab_upload, tab_evidence, tab_verify, tab_timeline, tab_claims, tab_ai = st.tabs(
    [
        "Upload evidence",
        "Evidence register",
        "Verify integrity",
        "Event timeline",
        "Claim Verifier",
        "AI Investigation Assistant",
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
        case_id if case_id else None,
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
        case_id if case_id else None,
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
                options[selected_label],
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
                temp_path = Path(temp_dir) / timeline_file.name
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
