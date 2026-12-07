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
import os
import re
import hashlib
from datetime import datetime, timezone

from reports.proof_engine import export_bundle, freeze, replay_proof

from graphs.relationship_graph import build_relationship_graph, generate_graph_html
from reports.fsl_examination import (STATUS as FSL_STATUS, build_report as build_fsl_report,
                                     render_docx as render_fsl_docx, render_json as render_fsl_json,
                                     render_markdown as render_fsl_markdown,
                                     render_pdf as render_fsl_pdf, manifest as fsl_manifest)

import streamlit.components.v1 as components

from pathlib import Path
import uuid
from vault.registration import Foundation
import tempfile

import streamlit as st
from ai_assistant.gated import export_findings, investigate_gated
from reports.gated_report import literal, report_sections, verified_findings
from ai_assistant.scoped import related_records, run_scope
from ai_assistant.gated import capture
from vault.blockchain_ledger import (
    init_blockchain_db, registration_checkpoint,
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
from auth import (AuthStore, clear_sensitive_state, render_auth_gate,
                  reset_workspace, workspace_inventory, workspace_is_designated_demo)

ROOT = Path(os.environ.get("PROOFTRAIL_DATA_DIR", Path(__file__).parent)).resolve()
DB_PATH = ROOT / "prooftrail.sqlite3"
EVENT_DB_PATH = ROOT / "events.sqlite3"
VAULT_DIR = ROOT / "vault"
REPORTS_DIR = ROOT / "reports"
BLOCKCHAIN_DB_PATH = ROOT / "prooftrail_blockchain.sqlite3"
SIGNING_KEY_PATH = VAULT_DIR / "keys" / "prooftrail_ed25519.pem"
AUTH_DB_PATH = ROOT / "auth.sqlite3"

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

    def pdf_text(value):
        text = re.sub(r"\\([^\w\s]|_)", r"\1", value)
        return escape(text.replace("→", " to "))

    story = []
    after_heading = False
    for line in report_text.splitlines():
        line = line.strip()
        if not line:
            if not after_heading:
                story.append(Spacer(1, 4))
            continue
        after_heading = line.startswith("#")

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
                pdf_text(line[2:]),
                styles["ReportTitle"],
            ))

        elif line.startswith("## "):
            story.append(Paragraph(
                pdf_text(line[3:]),
                styles["SectionHeading"],
            ))

        elif line.startswith("### ") or line.startswith("#### "):
            heading = line.lstrip("# ").strip()
            story.append(Paragraph(
                f"<b>{pdf_text(heading)}</b>",
                styles["BodyText"],
            ))

        elif line.startswith("- "):
            content = pdf_text(line[2:])
            story.append(Paragraph(
                f"&bull; {content}",
                styles["SmallText"],
            ))

        else:
            story.append(Paragraph(
                pdf_text(line),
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

auth_store = AuthStore(AUTH_DB_PATH)
render_auth_gate(st, auth_store, int(os.environ.get("PROOFTRAIL_AUTH_TIMEOUT_SECONDS", "1800")))
if (ROOT / ".prooftrail-reset-in-progress").exists():
    st.error("Workspace reset is in progress. Please retry after it completes.")
    st.stop()

init_db(DB_PATH)
init_event_db(EVENT_DB_PATH)
init_blockchain_db(BLOCKCHAIN_DB_PATH)

st.title("ProofTrail")
st.caption("Offline multi-source digital forensic investigation")

with st.sidebar:
    st.header("Case")
    name = st.text_input("New case name")
    if st.button("Create case", disabled=not name.strip()):
        st.session_state["selected_case"] = create_case(DB_PATH, name)
    st.divider()
    st.subheader("Data Management")
    reset_allowed = workspace_is_designated_demo(ROOT)
    if not reset_allowed:
        st.caption("Reset is disabled: this is not a designated demonstration workspace.")
    if st.button("Reset All Data", disabled=not reset_allowed, type="secondary", use_container_width=True):
        st.session_state["reset_dialog"] = True
    if st.session_state.get("reset_dialog") and reset_allowed:
        affected = workspace_inventory(ROOT)
        st.warning("This will affect exactly: " + "; ".join(f"{key}: {value}" for key, value in affected.items()))
        st.caption("A verified recoverable archive will be created before active data is cleared. Accounts, audit logs, keys, models, adapters, datasets, benchmarks and source are preserved.")
        reset_password = st.text_input("Re-enter your password", type="password", key="reset-password")
        reset_phrase = st.text_input("Type RESET ALL", key="reset-phrase")
        if st.button("Confirm permanent workspace reset", type="primary", use_container_width=True):
            analyst = st.session_state.get("authenticated", {})
            ok, _, reason = auth_store.authenticate(reset_password and analyst.get("username"), reset_password, st.session_state["auth_session_id"])
            if not ok:
                st.error("Password reauthentication failed." if reason != "throttled" else "Too many attempts; try again shortly.")
            elif reset_phrase != "RESET ALL":
                st.error("Confirmation phrase must be exactly RESET ALL.")
            else:
                try:
                    archive, counts = reset_workspace(ROOT, init_db=init_db, init_event_db=init_event_db, init_blockchain_db=init_blockchain_db)
                    auth_store.audit(analyst.get("username"), f"workspace_reset:{ROOT}:{archive}", st.session_state["auth_session_id"])
                    clear_sensitive_state(st.session_state)
                    st.session_state.pop("reset_dialog", None)
                    st.success(f"Workspace reset complete. Archive: {archive}")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Reset aborted; active data was not cleared: {exc}")
    cases = list_cases(DB_PATH)
    if not cases:
        st.info("Create a case to begin.")
        st.stop()
    case_id = st.selectbox("Case", list(cases), key="selected_case",
                           format_func=lambda key: f"{cases[key]} ({key})")
    if st.session_state.get("active_case") != case_id:
        st.session_state.pop("proof_path", None)
        for key in ("show_case_report", "gated_run", "gated_receipts", "manual_receipt", "gated_snapshot", "fsl_report", "fsl_manifest"):
            st.session_state.pop(key, None)
        st.session_state["active_case"] = case_id
    st.caption("Use fictional evidence while developing.")
    analyst = st.session_state.get("authenticated", {})
    st.caption(f"Signed in: {analyst.get('display_name', analyst.get('username', 'Analyst'))}")
    if st.button("Log out", use_container_width=True):
        auth_store.audit(analyst.get("username"), "logout", st.session_state["auth_session_id"])
        clear_sensitive_state(st.session_state)
        st.session_state.pop("authenticated", None)
        st.rerun()
tab_upload, tab_evidence, tab_timeline, tab_investigator, tab_claims, tab_graph, tab_fsl = st.tabs(
    [
        "Upload Evidence",
        "Evidence Register & Hash Value Integrity",
        "Event Timeline & Dataset Analysis",
        "AI Investigation Bot",
        "Claim Verifier",
        "Relationship Graph",
        "FSL Examination Report",
    ]
)





# --------------------------------------------------
# TAB 1: EVIDENCE UPLOAD
# --------------------------------------------------

foundation = Foundation(DB_PATH, VAULT_DIR, BLOCKCHAIN_DB_PATH, EVENT_DB_PATH)


@st.cache_data(show_spinner=False, max_entries=32)
def cached_dataset_profile(case_id, snapshot_key, events, inventory_count):
    """Cache only deterministic profile data, scoped by case and evidence snapshot."""
    from ai_assistant.profiling import profile
    return profile(events, source_inventory=[None] * inventory_count)


def signing_key():
    return load_or_create_signing_key(SIGNING_KEY_PATH, st.secrets["prooftrail_key_password"])


def custody_work(action, evidence, work, actor="local examiner"):
    from vault.custody import Custody
    return Custody(BLOCKCHAIN_DB_PATH).run(
        case_id,actor,signing_key(),str(uuid.uuid4()),action,
        [item for item in evidence if item],work)


def custody_value(action, evidence, work, label, artifact, actor="local examiner"):
    def perform():
        value=work()
        return value,label(value) if callable(label) else label,artifact(value)
    return custody_work(action,evidence,perform,actor)[0]


def acquisition_fields(prefix, case):
    widget = f"{prefix}_{case}_operation"
    new = st.button("Start separate acquisition", key=widget + "_new")
    if widget not in st.session_state or new:
        st.session_state[widget] = str(uuid.uuid4())
    operation = st.text_input("Acquisition operation UUID (reuse for retry)", key=widget)
    expected = st.text_input("Optional acquisition SHA-256", key=widget + "_hash")
    return operation, expected


def register_upload(upload, examiner, description, operation, expected):
    data=upload.getvalue()
    identity="EV-"+uuid.UUID(operation).hex.upper()
    return custody_value("REGISTER",[identity],lambda: foundation.register(
        case_id,upload.name,data,examiner,description,signing_key,operation,expected),
        "registered",lambda _:data,examiner)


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

with tab_evidence:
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
            identity=options[selected_label]
            try:
                result=custody_value("INSPECT",[identity],
                    lambda: verify_evidence(DB_PATH,identity,case_id,VAULT_DIR),
                    lambda value:value["status"],lambda value:json.dumps(value,sort_keys=True).encode())
            except Exception as exc:
                st.error(f"Inspection unavailable: {exc}")
                result={"status":"INSPECTION_ERROR"}
            if result["status"] == "UNCHANGED":
                st.success(
                    "UNCHANGED - current file hash matches the intake hash."
                )

            elif result["status"] == "MISSING":
                st.error(
                    "MISSING - stored evidence file cannot be found."
                )

            elif result["status"] == "MODIFIED":
                st.error(
                    "MODIFIED - current file hash does not match the intake hash."
                )

            st.write(
                "Intake hash:",
                result.get("expected_sha256", "Not available"),
            )

            st.write(
                "Current hash:",
                result.get("actual_sha256", "Not available"),
            )


# --------------------------------------------------
# TAB 4: EVENT TIMELINE
# --------------------------------------------------

with tab_upload:
    st.subheader("Import evidence into the event timeline")

    st.write("Import a supported source file. ProofTrail preserves its original bytes "
             "and extracts records into the timeline.")

    source_type = st.selectbox(
        "Select source type",
        ["CDR", "UPI", "CHAT", "SYSLOG", "WHATSAPP", "JSON", "JSONL", "AUTH_SYSLOG", "OTRF_WINDOWS", "ZEEK_CONN", "EML"],
    )
    native_format=source_type in {"WHATSAPP","JSON","JSONL","AUTH_SYSLOG","OTRF_WINDOWS","ZEEK_CONN","EML"}
    native_options={"locale":st.selectbox("WhatsApp date order",["DMY","MDY"])} if source_type=="WHATSAPP" else None

    timeline_files = st.file_uploader(
        "Choose files with the selected source profile",
        type=["txt","log","json","jsonl","eml"] if native_format else ["csv"],
        accept_multiple_files=True, key="timeline_upload",
    )

    timeline_received_by = st.text_input("Received by", value="Examiner 1", key="timeline_received_by")
    timeline_description = st.text_input("Evidence description", value="", key="timeline_description")
    timeline_op, timeline_hash = acquisition_fields("timeline", case_id)
    zone = st.text_input("Source timezone for timestamps without offset (IANA name)")
    multi = len(timeline_files) > 1
    profiles_confirmed = not multi or st.checkbox(f"Confirm {source_type} applies to every selected file",
                                                  key=f"batch-profile-{case_id}-{source_type}")
    if timeline_files and st.button("Register and import selected sources", type="primary",
                                    disabled=not profiles_confirmed):
        try:
            namespace = uuid.UUID(timeline_op)
            if namespace.version != 4:
                raise ValueError("Acquisition operation must be a UUIDv4.")
            if multi and timeline_hash.strip():
                raise ValueError("Use single-file acquisition to enter an expected SHA-256.")
            signatures = [(upload.name, hashlib.sha256(upload.getvalue()).hexdigest()) for upload in timeline_files]
            if len(set(signatures)) != len(signatures):
                raise ValueError("Duplicate file selections. Use separate operations for distinct acquisitions.")
        except ValueError as exc:
            st.error(f"Import incomplete: {exc}")
        else:
            for timeline_file, (filename, checksum) in zip(timeline_files, signatures):
                try:
                    operation = timeline_op
                    if multi:
                        identity_bytes = hashlib.sha256(namespace.bytes + json.dumps([filename, checksum]).encode()).digest()
                        operation = str(uuid.UUID(bytes=identity_bytes[:16], version=4))
                    identity = register_upload(timeline_file, timeline_received_by, timeline_description, operation, timeline_hash)
                    count = custody_value("INGEST", [identity], lambda: foundation.ingest(
                        case_id, identity, source_type, zone.strip() or None, options=native_options),
                        "ingested", lambda count: json.dumps([source_type, zone, native_options, count]).encode())
                    st.success(f"{filename}: registered {identity} and ingested {count} records.")
                except Exception as exc:
                    st.error(f"{filename}: import incomplete: {exc}")
    operations = foundation.operations(case_id)
    if operations:
        st.dataframe([{k: op[k] for k in ("id", "state", "block_id", "ingestion")} for op in operations])
        chosen = st.selectbox("Existing acquisition", [op["id"] for op in operations])
        if st.button("Resume custody registration"):
            try:
                acquisition=json.loads(foundation.operation(case_id,chosen)["manifest"])
                custody_value("REGISTER",[chosen],lambda:foundation.resume(case_id,chosen,signing_key),
                              "registration resumed",lambda _:json.dumps(acquisition,sort_keys=True).encode(),
                              acquisition["received_by"])
                st.success("Custody registration verified.")
            except Exception as exc:
                st.error(f"Recovery required: {exc}")
        if st.button("Verify and ingest selected acquisition"):
            try:
                count=custody_value("INGEST",[chosen],lambda: foundation.ingest(
                    case_id,chosen,source_type,zone.strip() or None,options=native_options),
                    "ingested",lambda count:json.dumps([source_type,zone,native_options,count]).encode())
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
                ["ALL", *sorted({event["source_type"] for event in all_events})],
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
# TAB 5B: DETERMINISTIC DATASET ANALYSIS
# --------------------------------------------------

with tab_timeline:
    from ai_assistant.profiling import profile
    from ai_assistant.folder_monitor import FolderMonitor, MonitorConfig
    st.subheader("Automatic evidence-aware dataset analysis")
    st.caption("Statistics are computed from parsed, source-bound timeline records. Model interpretation requires a separate explicit investigation authorization.")
    dataset_authorized = st.checkbox("Authorize profiling this case", key=f"profile-auth-{case_id}")
    if dataset_authorized:
        dataset_events = get_events(EVENT_DB_PATH, case_id)
        operations = foundation.operations(case_id)
        snapshot_key = hashlib.sha256(json.dumps(dataset_events, sort_keys=True, default=str).encode()).hexdigest()
        dataset_profile = cached_dataset_profile(case_id, snapshot_key, dataset_events, len(operations))
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Evidence files", dataset_profile["source_count"])
        c2.metric("Parsed records", dataset_profile["parsed_records"])
        c3.metric("Rejected records", dataset_profile["rejected_records"])
        c4.metric("Duplicate observations", dataset_profile["duplicate_observations"])
        st.json({k: dataset_profile[k] for k in ("timestamp_range", "source_types", "event_distributions",
                                                   "data_quality_limitations")})
        if dataset_profile.get("network"):
            st.subheader("Network connection profile")
            st.json(dataset_profile["network"])
        st.subheader("Recorded entities and relationships")
        st.dataframe([{"Entity":k,"Activity":v} for k,v in dataset_profile["supported_entities"].items()], hide_index=True)
        st.dataframe([{"Relationship":k,"Observations":v} for k,v in dataset_profile["recorded_relationships"].items()], hide_index=True)
        st.subheader("Evidence fingerprints")
        hashes=[]
        for operation in operations:
            try:
                manifest=json.loads(operation["manifest"])
                hashes.append({"Evidence ID":operation["id"],"Filename":manifest.get("filename"),
                               "SHA-256":manifest.get("sha256"),"Ingestion":operation.get("ingestion")})
            except (TypeError,ValueError,KeyError):
                continue
        st.dataframe(hashes, hide_index=True)

    st.divider()
    st.subheader("Authorized completed-file monitoring")
    st.caption("Disabled by default. This processes completed files only when the examiner explicitly starts polling.")
    monitor_dir = st.text_input("Approved local evidence directory", key=f"monitor-dir-{case_id}")
    monitor_source = st.selectbox("Monitoring ingestion profile", ["CDR", "UPI", "CHAT", "SYSLOG"], key=f"monitor-source-{case_id}")
    monitor_authorized = st.checkbox("Authorize this case and directory", key=f"monitor-auth-{case_id}")
    monitor_key = f"monitor-{case_id}"
    if monitor_authorized and monitor_dir:
        try:
            state_path = ROOT / "monitor_state" / f"{case_id}.json"
            if monitor_key not in st.session_state:
                st.session_state[monitor_key] = FolderMonitor(
                    foundation, case_id, MonitorConfig(monitor_dir, monitor_source), state_path, signing_key)
            monitor = st.session_state[monitor_key]
            b1,b2,b3,b4 = st.columns(4)
            if b1.button("Start", key=monitor_key+"-start"): monitor.start()
            if b2.button("Poll completed files", key=monitor_key+"-poll"): st.session_state[monitor_key+"-last"] = monitor.poll()
            if b3.button("Pause", key=monitor_key+"-pause"): monitor.pause()
            if b4.button("Stop", key=monitor_key+"-stop"): monitor.stop()
            st.json({"status": monitor.status(), "last_poll": st.session_state.get(monitor_key+"-last", {})})
        except (OSError, ValueError, TypeError) as exc:
            st.error(f"Monitoring unavailable: {exc}")


# TAB 6: CLAIM VERIFIER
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
        if result.get(key):
            st.write(label)
            st.dataframe(result[key], hide_index=True)
    for warning in result.get("warnings", []):
        st.warning(warning)


with tab_investigator:
    from investigator_ui import workspace
    workspace(foundation,case_id,REPORTS_DIR,signing_key,custody_value,create_pdf_report)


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

with tab_investigator:
    with st.expander("Registration custody checkpoint"):
        st.caption("Global registration ledger head. Store the digest through a trusted external channel.")
        if st.button("Check and export ledger head"):
            try:
                checkpoint = registration_checkpoint(BLOCKCHAIN_DB_PATH)
                st.json(checkpoint)
                st.download_button("Download ledger head",json.dumps(checkpoint),file_name="registration-head.json")
            except (ValueError,OSError) as exc:
                st.error(str(exc))
    st.subheader("AI Investigation Assistant")
    question = st.text_area("Investigation question", key=f"ai-question-{case_id}")
    window = st.number_input("Pattern window in minutes", 1, 1440, 30, key="pattern-window")
    with st.expander("Local multilingual evidence search"):
        if st.button("Retrieve matching records",disabled=not question.strip()):
            import subprocess
            from investigator_ui import semantic_records
            try:
                st.json(semantic_records(capture(foundation,case_id),question))
            except (ValueError,OSError,subprocess.SubprocessError) as exc:
                st.warning(f"Local semantic retrieval unavailable: {exc}")
    with st.expander("Interpret question before confirming scope"):
        source = st.radio("Interpreter", ["keyword","gemma"], horizontal=True)
        if st.button("Suggest scope", disabled=not question.strip()):
            from ai_assistant.interpretation import interpret
            try:
                suggestion = interpret(capture(foundation,case_id),question,source)
                st.json(suggestion)
                st.caption("Review against the original question and enter approved fields below. Suggestions never submit a claim.")
            except Exception as exc:
                st.warning(f"Interpretation unavailable: {exc}")
    workflow = st.selectbox("Workflow", ["Scoped investigation", "Original proposer"])
    if workflow == "Scoped investigation":
        operation = st.selectbox("Intent", ["DISCOVER", "VERIFY", "LEADS"])
        mode = st.selectbox("Proposal source", ["DETERMINISTIC", "AI", "COMBINED"], disabled=operation=="LEADS")
        typed = None if operation=="LEADS" else claim_form("investigation-scope")
        confirmed = st.checkbox("I confirm the fields match the investigation question", key=f"confirm-{case_id}")
        disabled = not confirmed or (typed is None and operation!="LEADS")
    else:
        disabled = not question.strip()
    investigated_now = st.button("Investigate", disabled=disabled)
    if investigated_now:
        st.session_state.pop("gated_run", None)
        st.session_state.pop("gated_receipts", None)
        try:
            with st.spinner("Retrieving records and checking typed proposals"):
                if workflow == "Scoped investigation":
                    snapshot = capture(foundation,case_id)
                    run = run_scope(snapshot,dict(case_id=case_id,operation=operation,claim=typed),mode,question)
                else:
                    run, snapshot = investigate_gated(foundation, case_id, question, window_minutes=window)
                st.session_state["gated_run"] = run
                st.session_state["gated_snapshot"] = snapshot
        except Exception as exc:
            st.error(f"Investigation did not run: {exc}")

    run = st.session_state.get("gated_run")
    if run:
        if run["model_error"]:
            st.text(run["model_error"])
        st.write(f"Model: {run['config']['model']} | Retrieved records: {len(run['retrieved'])}")
        if run["retrieved"]:
            with st.expander("Retrieved case records"):
                st.dataframe(run["retrieved"], hide_index=True)
        st.markdown("#### Unverified AI narrative")
        st.text(run["narrative"] or "No narrative produced.")
        for title, verified in (("Verifier-supported candidates awaiting replay", True), ("Other proposals for review", False)):
            st.markdown(f"#### {title}")
            for item in run["proposals"]:
                if (item["decision"]["status"] == "VERIFIED") == verified:
                    st.json(item["claim"])
                    st.write(", ".join(item.get("origins", [])))
                    show_decision(item["decision"])
        st.markdown("#### Unverified investigative leads")
        if run.get("scope") and run["scope"]["operation"]=="LEADS":
            frozen = st.session_state["gated_snapshot"]
            anchors = [e["event_id"] for e in frozen["snapshot"]]
            if anchors:
                anchor = st.selectbox("Related records anchor",anchors)
                st.dataframe(related_records(frozen,anchor,window)["references"],hide_index=True)
        for index, lead in enumerate(run["patterns"]["leads"], 1):
            with st.expander(f"{lead['kind']} · lead {index}"):
                st.dataframe(lead["references"], hide_index=True)
                for finding in lead["atomic_findings"]:
                    show_decision(finding["decision"])
        if run.get("rejected"):
            with st.expander("Rejected proposals"):
                st.json(run["rejected"])
        if run.get("limited"):
            st.warning("Candidate budget reached. Discovery may be incomplete.")
        st.json(run["omission_check"])
        st.download_button("Download investigation audit JSON", json.dumps(run, indent=2),
                           file_name=f"{case_id}_investigation.json", mime="application/json")
        can_sign = any(item["decision"]["status"] == "VERIFIED" for item in
                       run["proposals"] + [item for lead in run["patterns"]["leads"]
                                           for item in lead["atomic_findings"]])
        retry_signing = st.button("Retry proof export", disabled=not can_sign)
        if can_sign and (investigated_now or retry_signing):
            try:
                view=st.session_state["gated_snapshot"]
                st.session_state["gated_receipts"]=custody_value(
                    "PROOF_EXPORT",[e["source_evidence_id"] for e in view["snapshot"]],
                    lambda:export_findings(foundation,view,run,REPORTS_DIR,signing_key()),
                    "proof batch created",
                    lambda receipts:json.dumps([hashlib.sha256(Path(r["path"]).read_bytes()).hexdigest()
                                               for r in receipts]).encode())
            except Exception as exc:
                st.error(f"Export unavailable: {exc}")
        receipts = st.session_state.get("gated_receipts", [])
        if receipts:
            locally_verified, rejected = verified_findings(foundation,case_id,receipts)
            st.write(f"Replay-backed findings: {len(locally_verified)} | Rejected or stale: {rejected}")
            valid_digests = {item["digest"] for item in locally_verified}
        else:
            valid_digests = set()
        for index, receipt in enumerate((r for r in receipts if r["digest"] in valid_digests), 1):
            path = Path(receipt["path"])
            if path.is_file():
                st.code(receipt["digest"])
                st.download_button(f"Download proof {index}", path.read_bytes(),
                                   file_name=path.name, key=f"gated-proof-{index}")



# --------------------------------------------------
# TAB 7: PROOF GENERATION & REPLAY
# --------------------------------------------------

def current_composite(receipt):
    from ai_assistant.gated import capture
    from reports.bound_proof import canonical,digest
    from reports.compositional import replay_isolated
    if not receipt or receipt["case"]!=case_id:
        raise ValueError("No graph proof for this case")
    fresh=capture(foundation,case_id,bounded=True)
    if digest(canonical(fresh["snapshot"]))!=receipt["snapshot"] or fresh["legacy_count"]!=receipt["legacy_count"]:
        raise ValueError("Graph proof snapshot is stale")
    result=replay_isolated(receipt["path"],bytes.fromhex(receipt["key"]),receipt["digest"])
    return result


def composite_panel():
    from reports.bound_proof import unique_object
    from reports.compositional import manifest as graph_manifest
    kind=st.selectbox("Composite claim family",["EVENT_SEQUENCE","TEMPORAL_CORRELATION","TRANSACTION_PATH","COMPOSITE_CLAIM"])
    if kind in {"EVENT_SEQUENCE","TEMPORAL_CORRELATION"}:
        events={e["event_id"]:e for e in get_events(EVENT_DB_PATH,case_id,max_events=2000)}
        ids=st.multiselect("Exact events in selection order",list(events),
                           format_func=lambda k:f"{events[k]['event_time_utc']} | {events[k]['event_type']} | {k}",
                           max_selections=2 if kind=="TEMPORAL_CORRELATION" else 8)
        text=None
        skew=st.number_input("Composite clock uncertainty (ms)",min_value=0,max_value=86400000,step=1)
        limit=st.number_input("Inclusive correlation duration (ms)",min_value=0,max_value=86400000,step=1) if kind=="TEMPORAL_CORRELATION" else None
    else:
        st.caption("Enter a JSON array of exact successful TRANSFER claims for a path, or typed child claims for a conjunction. Select event IDs from the timeline.")
        text=st.text_area("Typed child claims JSON",value="[]",max_chars=32768)
    confirmed=st.checkbox("I confirm the exact compositional claim")
    if st.button("Verify and sign graph",disabled=not confirmed):
        st.session_state.pop("composite_receipt",None)
        if text is None:
            claim=dict(type=kind,event_ids=ids,clock_uncertainty_ms=skew)
            if limit is not None:
                claim["within_ms"]=limit
        else:
            claim={"type":kind,"transfers" if kind=="TRANSACTION_PATH" else "children":
                   json.loads(text,object_pairs_hook=unique_object)}
        bundle=graph_manifest(foundation,case_id,claim)
        REPORTS_DIR.mkdir(parents=True,exist_ok=True)
        path=REPORTS_DIR/f"{uuid.uuid4()}.ptbundle"
        key=signing_key()
        fingerprint=custody_value("PROOF_EXPORT",[s["registration"]["evidence_id"] for s in bundle["sources"]],
                                   lambda:export_bundle(path,bundle,key),"graph exported",lambda _:path.read_bytes())
        st.session_state["composite_receipt"]=dict(case=case_id,path=str(path),digest=fingerprint,
            key=key.public_key().public_bytes_raw().hex(),snapshot=bundle["snapshot_sha256"],legacy_count=bundle["legacy_count"])
    receipt=st.session_state.get("composite_receipt")
    if receipt and receipt["case"]==case_id:
        if st.button("Independently replay graph"):
            result=current_composite(receipt)
            st.write("Graph replay: "+result["nodes"][result["root"]]["status"])
            st.json(result)
        st.code(receipt["digest"])
        st.download_button("Download graph proof",Path(receipt["path"]).read_bytes(),file_name="graph.ptbundle")


with tab_claims:
    with st.expander("Compositional verification"):
        try:
            composite_panel()
        except (ValueError,OSError,KeyError,TypeError,RecursionError) as exc:
            st.error(f"Graph unavailable: {exc}")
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
                key = signing_key()
                fingerprint=custody_value("PROOF_EXPORT",[e["source_evidence_id"] for e in manifest["snapshot"]],
                    lambda:export_bundle(path,manifest,key),"created",lambda _:path.read_bytes())
                st.session_state["manual_receipt"] = dict(path=str(path), digest=fingerprint,
                    key=key.public_key().public_bytes_raw().hex())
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

with tab_investigator:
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

    reviewer_notes = st.text_area("Reviewer notes", key=f"report-notes-{case_id}")
    if st.button("Generate Investigation Report", type="primary"):
        st.session_state["show_case_report"] = True

    report_text = None
    if st.session_state.get("show_case_report"):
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
                f"# {literal(report_title)}",
                "",
                f"**Case ID:** {case_id}",
                f"**Examiner:** {literal(report_examiner)}",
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
                        f"### {literal(item['filename'])}",
                        f"- Evidence ID: {item['evidence_id']}",
                        f"- SHA-256: {item['sha256']}",
                        f"- Received by: {literal(item['received_by'])}",
                        f"- Received at (UTC): {item['received_at_utc']}",
                        f"- Description: {literal(item['description'])}",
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
                    report_lines.append(f"- {literal(source)}: {count}")
            else:
                report_lines.append("No timeline events found.")

            report_lines.extend([
                "",
                "### Event Records",
                "",
            ])

            for event in case_events:
                report_lines.extend([
                    f"#### Event ID: {literal(event['event_id'])}",
                    f"- Time (UTC): {literal(event['event_time_utc'])}",
                    f"- Source: {literal(event['source_type'])}",
                    f"- Event type: {literal(event['event_type'])}",
                    f"- Actor: {literal(event['actor'])}",
                    f"- Target: {literal(event['target'])}",
                    f"- Amount: {literal(event['amount'])}",
                    f"- Message: {literal(event['message'])}",
                    f"- Source evidence ID: {literal(event['source_evidence_id'])}",
                    "",
                ])

            receipts = list(st.session_state.get("gated_receipts", []))
            if st.session_state.get("manual_receipt"):
                receipts.append(st.session_state["manual_receipt"])
            def render_report():
                sections = report_sections(foundation, case_id, receipts, run_for_report, reviewer_notes)
                receipt=st.session_state.get("composite_receipt")
                if receipt and receipt["case"]==case_id:
                    try:
                        replayed=current_composite(receipt)
                        node=replayed["nodes"][replayed["root"]]
                        if node["status"]=="VERIFIED":
                            sections.extend(["## Replay-backed compositional finding","",
                                             f"- Claim: {literal(json.dumps(node['claim'],sort_keys=True))}",
                                             f"- Manifest SHA-256: {receipt['digest']}",""])
                    except (OSError,ValueError,KeyError):
                        pass
                return "\\n".join([*report_lines, *sections,
                    "## Scope and limitations", "",
                    "Findings describe records under the verification rules and are scoped to the "
                    "snapshot checked when this report was rendered. Evidence authenticity and "
                    "legal admissibility require separate review."])

            run_for_report = st.session_state.get("gated_run")
            report_text=custody_value("REVIEW",[e["source_evidence_id"] for e in case_events],
                                      render_report,"report prepared",lambda text:text.encode())

            st.metric("Evidence items", len(evidence_rows))
            st.metric("Timeline events", len(case_events))

        except Exception as exc:
            st.error(f"Report generation failed: {exc}")

    # Show and download generated report
    if report_text:
        st.divider()
        st.subheader("Generated Report Preview")

        st.markdown(report_text)

        def export_reviewed_report(pdf=False):
            def render():
                text=render_report()
                return create_pdf_report(text) if pdf else text.encode("utf8")
            return custody_value("REPORT_EXPORT",[e["source_evidence_id"] for e in case_events],
                                 render,"PDF prepared" if pdf else "Markdown prepared",lambda data:data)

        st.download_button(
            "Download Investigation Report",
            data=export_reviewed_report,
            file_name=f"{case_id}_investigation_report.md",
            mime="text/markdown",
            key="download_case_report",
        )
        st.download_button(
            "Download Investigation Report (PDF)",
            data=lambda: export_reviewed_report(True),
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
            relationship_graph, graph_diagnostics = build_relationship_graph(
                EVENT_DB_PATH,
                case_id,
                return_diagnostics=True,
            )

            with st.expander("Cross-source identifier associations"):
                from graphs.associations import associations
                if st.button("Examine cross-source identifiers"):
                    view=capture(foundation,case_id)
                    options=custody_value("EXAMINE",[e["source_evidence_id"] for e in view["snapshot"]],
                                          lambda:associations(view),"association review",
                                          lambda result:json.dumps(result,sort_keys=True).encode())
                    st.session_state["association-view"]=(case_id,options,view)
                cached=st.session_state.get("association-view")
                if cached and cached[0]==case_id and cached[1]:
                    selected=st.selectbox("Candidate literal",cached[1],format_func=lambda r:r["identifier"])
                    st.json(selected)
                    reason=st.text_input("Examiner rationale for associating these observations")
                    if st.button("Attest examiner association",disabled=not reason.strip()):
                        from ai_assistant.gated import snapshot_id
                        if snapshot_id(capture(foundation,case_id))!=snapshot_id(cached[2]):
                            st.warning("Snapshot changed; examine associations again.")
                        else:
                            record=dict(selected,state="examiner-confirmed",reason=reason,snapshot=snapshot_id(cached[2]))
                            payload=json.dumps(record,sort_keys=True).encode()
                            _,receipt=custody_work("REVIEW",[e["evidence_id"] for e in selected["references"]],
                                lambda:(record,"association reviewed",payload))
                            st.download_button("Save association and custody receipt",
                                json.dumps(dict(record=record,block=receipt)),file_name="association-review.json")
            node_count = relationship_graph.number_of_nodes()
            edge_count = relationship_graph.number_of_edges()

            col1, col2 = st.columns(2)
            col1.metric("Entities (nodes)", node_count)
            col2.metric("Relationships (edges)", edge_count)

            st.caption(
                f"Case {graph_diagnostics['case_id']} · "
                f"{graph_diagnostics['events']:,} stored events · "
                f"Sources: {', '.join(f'{k}={v:,}' for k, v in sorted(graph_diagnostics['source_types'].items())) or 'none'}"
            )

            if node_count == 0 or edge_count == 0:
                st.warning(
                    "No relationships are available for the selected case. "
                    f"{graph_diagnostics['missing_endpoints']:,} of "
                    f"{graph_diagnostics['events']:,} events lacked both relationship endpoints. "
                    "No nodes or edges were fabricated."
                )
                if graph_diagnostics["events"] == 0:
                    populated_cases = []
                    for candidate_id, candidate_name in cases.items():
                        if candidate_id == case_id:
                            continue
                        try:
                            candidate_count = len(get_events(EVENT_DB_PATH, candidate_id))
                        except (OSError, ValueError):
                            candidate_count = 0
                        if candidate_count:
                            populated_cases.append(
                                f"{candidate_name} ({candidate_id}): {candidate_count:,} events"
                            )
                    if populated_cases:
                        st.info(
                            "This case has registered evidence but no normalized timeline events. "
                            "Select a case with matching normalized events, if it is the intended acquisition:\n\n"
                            + "\n".join(f"- {item}" for item in populated_cases)
                        )
            else:
                with tempfile.TemporaryDirectory() as temp_dir:
                    graph_path = Path(temp_dir) / "relationship_graph.html"
                    graph_run = st.session_state.get("gated_run", {})
                    leads = graph_run.get("patterns", {}).get("leads", [])
                    selected_lead = st.selectbox("Highlight investigation lead", [None, *range(len(leads))],
                        key=f"graph-lead-{case_id}-{len(leads)}",
                        format_func=lambda idx: "None" if idx is None else f"{idx + 1}. {leads[idx]['kind']}")
                    highlighted = {ref["event_id"] for ref in leads[selected_lead]["references"]} if selected_lead is not None else ()
                    if selected_lead is not None:
                        st.dataframe(leads[selected_lead]["references"],hide_index=True)
                    generate_graph_html(relationship_graph, graph_path, highlighted)
                    graph_html = graph_path.read_text(encoding="utf-8")
                st.markdown(
                    """
                    **Relationship Legend**

                    🔵 CDR — Call Records

                    🟢 UPI — Financial Transactions

                    🟣 CHAT — Chat Records

                    🟠 SYSLOG — System Activity

                    🔴 ZEEK_CONN — Network Connections (source IP → destination IP)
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

# --------------------------------------------------
# MODULE 7: FSL EXAMINATION REPORT
# --------------------------------------------------

with tab_fsl:
    st.subheader("FSL Examination Report")
    st.caption("ProofTrail academic/research report requiring examiner review; not an official Karnataka FSL template.")
    evidence_rows = list_evidence(DB_PATH, case_id)
    case_events = get_events(EVENT_DB_PATH, case_id)
    snapshot_hash = hashlib.sha256(json.dumps(case_events, sort_keys=True, default=str).encode()).hexdigest()
    fsl = st.session_state.get("fsl_report")
    if fsl and fsl["case"]["snapshot_sha256"] != hashlib.sha256(json.dumps(fsl.get("events", []), sort_keys=True, default=str).encode()).hexdigest():
        st.warning("The case changed after this report was prepared. The previous report remains preserved in this session; generate a new report.")

    left, right = st.columns(2)
    with left:
        institution = st.text_input("Institution / laboratory", value="ProofTrail Research Workstation", key=f"fsl-institution-{case_id}")
        department = st.text_input("Department / forensic division", value="Digital Forensics", key=f"fsl-department-{case_id}")
        report_number = st.text_input("Report number", value=f"PT-FSL-{case_id[:8].upper()}", key=f"fsl-report-number-{case_id}")
        crime_number = st.text_input("Crime number / FIR reference", key=f"fsl-crime-{case_id}")
        requesting_authority = st.text_input("Requesting authority", key=f"fsl-authority-{case_id}")
        examiner = st.text_input("Examiner name", value=st.session_state.get("authenticated", {}).get("display_name", "Not provided"), key=f"fsl-examiner-{case_id}")
        designation = st.text_input("Examiner designation", value="Digital Forensic Examiner", key=f"fsl-designation-{case_id}")
    with right:
        registration_number = st.text_input("Registration number", key=f"fsl-registration-{case_id}")
        police_station = st.text_input("Police station", key=f"fsl-police-{case_id}")
        investigating_officer = st.text_input("Investigating officer", key=f"fsl-io-{case_id}")
        forwarding_letter = st.text_input("Forwarding letter number and date", key=f"fsl-forwarding-{case_id}")
        reviewer = st.text_input("Reviewer name", key=f"fsl-reviewer-{case_id}")
        examination_dates = st.text_input("Examination dates", key=f"fsl-dates-{case_id}")
        dispatch = st.text_input("Dispatch details", key=f"fsl-dispatch-{case_id}")
    requisition = st.text_area("Examination requisition (one question per line)", key=f"fsl-requisition-{case_id}")
    notes = st.text_area("Editable examiner description / review notes", key=f"fsl-notes-{case_id}")
    selected_sections = st.multiselect("Report sections", list("ABCDEFGHIJKLMNOPQRS"), default=list("ABCDEFGHIJKLMNOPQRS"), key=f"fsl-sections-{case_id}")
    st.write(f"Case UUID: `{case_id}` · Registered evidence: {len(evidence_rows)} · Normalized events: {len(case_events):,}")
    with st.expander("Evidence inventory preview", expanded=True):
        st.dataframe(evidence_rows, hide_index=True)

    if st.button("Generate FSL Report", type="primary", key=f"generate-fsl-{case_id}"):
        try:
            graph_model = build_relationship_graph(EVENT_DB_PATH, case_id)
            edge_details = []
            for source, target, attrs in graph_model.edges(data=True):
                edge_details.append({"source": source, "target": target, "label": attrs.get("label", ""),
                                     "count": attrs.get("count", 1), "evidence_refs": attrs.get("evidence_refs", [])[:50]})
            inventory = [dict(row) for row in evidence_rows]
            for row in inventory:
                row.setdefault("source_type", "Not recorded")
                row.setdefault("size_bytes", row.get("size_bytes", "Not recorded"))
            report = build_fsl_report(
                case_id=case_id, case_name=cases[case_id], evidence=inventory,
                events=case_events, operations=foundation.operations(case_id),
                metadata={"institution": institution, "department": department, "report_number": report_number,
                          "crime_number": crime_number, "requesting_authority": requesting_authority,
                          "examiner_name": examiner, "examiner_designation": designation,
                          "registration_number": registration_number, "police_station": police_station,
                          "investigating_officer": investigating_officer, "forwarding_letter": forwarding_letter,
                          "reviewer_name": reviewer, "examination_start": examination_dates,
                          "examination_completion": examination_dates, "dispatch_details": dispatch},
                requisition=requisition.splitlines(), selected_sections=selected_sections,
                investigation=st.session_state.get("gated_run"), graph={"nodes": graph_model.number_of_nodes(), "edges": graph_model.number_of_edges(), "edge_details": edge_details},
                analyst=st.session_state.get("authenticated", {}).get("username"), reviewer_notes=notes)
            st.session_state["fsl_report"] = report
            st.session_state.pop("fsl_manifest", None)
            st.success("FSL report draft generated from the current case snapshot.")
        except Exception as exc:
            st.error(f"FSL report generation failed: {exc}")

    fsl = st.session_state.get("fsl_report")
    if fsl:
        st.divider()
        st.subheader("Section-by-section preview")
        st.info(fsl["investigation_disclosure"])
        st.markdown(render_fsl_markdown(fsl))
        if fsl["status"] != "Examiner Approved":
            review_status = st.selectbox("Review state", ["Draft", "Under Review"], key=f"fsl-status-{case_id}")
            if st.button("Record examiner approval", key=f"fsl-approve-{case_id}"):
                fsl["status"] = "Examiner Approved"
                fsl["approval"] = {"approved": True, "approved_by": st.session_state.get("authenticated", {}).get("username", "Not provided"), "approved_utc": datetime.now(timezone.utc).isoformat()}
                st.session_state["fsl_report"] = fsl
                auth_store.audit(st.session_state.get("authenticated", {}).get("username"), "fsl_report_examiner_approved", st.session_state.get("auth_session_id", "unknown"))
                st.success("Examiner approval recorded. Any new evidence requires a new report.")
            elif review_status != fsl["status"]:
                fsl["status"] = review_status
                st.session_state["fsl_report"] = fsl
        pdf = render_fsl_pdf(fsl, case_events)
        docx = render_fsl_docx(fsl, case_events)
        data = render_fsl_json(fsl, case_events)
        markdown = render_fsl_markdown(fsl)
        export_manifest = fsl_manifest(fsl, markdown, pdf, docx, data)
        st.session_state["fsl_manifest"] = export_manifest
        st.caption(f"Report SHA-256: {export_manifest['report_sha256']} · Snapshot SHA-256: {export_manifest['snapshot_sha256']}")
        st.download_button("Download PDF", pdf, file_name=f"{fsl['report_number']}.pdf", mime="application/pdf", key=f"fsl-pdf-{case_id}")
        st.download_button("Download editable DOCX", docx, file_name=f"{fsl['report_number']}.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", key=f"fsl-docx-{case_id}")
        st.download_button("Download structured JSON", data, file_name=f"{fsl['report_number']}.json", mime="application/json", key=f"fsl-json-{case_id}")
