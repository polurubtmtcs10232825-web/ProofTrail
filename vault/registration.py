"""Recoverable registration and ingestion of preserved evidence."""
import csv
import json
import os
import re
import sqlite3
import tempfile
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from case_registry import require_case
from ingestors.csv_ingestors import ingest_cdr, ingest_chat, ingest_syslog, ingest_upi
from ingestors.event_store import save_events
from ingestors.native import MAX_BYTES, NATIVE, derive_native
from vault.blockchain_ledger import canonical_json, create_block, verify_blockchain
from vault.evidence_vault import init_db, sha256_bytes, storage_path

PARSERS = {"CDR": ingest_cdr, "CHAT": ingest_chat, "SYSLOG": ingest_syslog, "UPI": ingest_upi}
VERSION = "csv-v1"


def publish(stage, destination):
    """Publish a complete file without replacing a concurrent writer."""
    if os.name == "nt":
        os.rename(stage, destination)  # Windows rename fails if destination exists.
    else:
        os.link(stage, destination)


class Foundation:
    def __init__(self, db, root, ledger, events):
        self.db, self.root, self.ledger, self.events = map(Path, (db, root, ledger, events))
        init_db(self.db)
        with sqlite3.connect(self.db) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS acquisitions (
                id TEXT PRIMARY KEY, case_id TEXT NOT NULL, manifest TEXT NOT NULL,
                state TEXT NOT NULL, block_id TEXT, recipe TEXT, ingestion TEXT)""")

    def operations(self, case):
        require_case(self.db, case)
        with sqlite3.connect(self.db) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute("SELECT * FROM acquisitions WHERE case_id=?", (case,))]

    def operation(self, case, identity):
        require_case(self.db, case)
        with sqlite3.connect(self.db) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM acquisitions WHERE case_id=? AND id=?",
                               (case, identity)).fetchone()
        if row is None:
            raise ValueError("Unknown acquisition in selected case")
        manifest = json.loads(row["manifest"])
        if manifest.get("case_id") != case or manifest.get("evidence_id") != identity:
            raise ValueError("Acquisition manifest scope mismatch")
        return dict(row)

    def register(self, case, filename, data, examiner, description, key, operation, supplied_hash=""):
        require_case(self.db, case)
        if not filename or not examiner.strip():
            raise ValueError("Filename and examiner required")
        token = uuid.UUID(operation)
        if token.version != 4:
            raise ValueError("Operation must be a UUIDv4")
        identity = "EV-" + token.hex.upper()
        digest = sha256_bytes(data)
        if supplied_hash and supplied_hash.strip().lower() != digest:
            raise ValueError("Acquisition SHA-256 mismatch")
        manifest = dict(action="EVIDENCE_REGISTERED", case_id=case, evidence_id=identity,
                        filename=filename, sha256=digest, size_bytes=len(data), received_by=examiner,
                        description=description, supplied_sha256=supplied_hash.strip().lower())
        with sqlite3.connect(self.db) as conn:
            conn.execute("BEGIN IMMEDIATE")
            prior = conn.execute("SELECT manifest,state FROM acquisitions WHERE id=?", (identity,)).fetchone()
            if prior:
                saved = json.loads(prior[0])
                if any(saved[k] != v for k, v in manifest.items()):
                    raise ValueError("Operation ID already used for different input")
            else:
                if storage_path(self.root, case, identity).exists() or conn.execute(
                    "SELECT 1 FROM evidence WHERE evidence_id=?", (identity,)
                ).fetchone():
                    raise ValueError("Acquisition identity already exists outside this operation")
                manifest["received_at_utc"] = datetime.now(timezone.utc).isoformat()
                conn.execute("INSERT INTO acquisitions(id,case_id,manifest,state) VALUES(?,?,?,'PENDING')",
                             (identity, case, json.dumps(manifest)))
        path = storage_path(self.root, case, identity)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            if prior and prior[1] != "PENDING":
                raise ValueError("Previously stored evidence is missing; preserve the incident for review")
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as staging:
                stage = Path(staging.name)
                staging.write(data)
                staging.flush()
                os.fsync(staging.fileno())
            try:
                try:
                    publish(stage, path)
                except FileExistsError:
                    pass
            finally:
                stage.unlink(missing_ok=True)
        try:
            path.chmod(0o444)
        except OSError:
            pass
        self.resume(case, identity, key)
        return identity

    def _verified_bytes(self, manifest):
        path = storage_path(self.root, manifest["case_id"], manifest["evidence_id"])
        with path.open("rb") as source:
            data=source.read(manifest["size_bytes"]+1)
        if len(data)!=manifest["size_bytes"] or sha256_bytes(data) != manifest["sha256"]:
            raise ValueError("Stored evidence digest mismatch")
        return data, path

    def resume(self, case, identity, key):
        op = self.operation(case, identity)
        m = json.loads(op["manifest"])
        _, path = self._verified_bytes(m)
        with sqlite3.connect(self.db) as conn:
            values = (identity, case, m["filename"], str(path), m["size_bytes"], m["sha256"],
                      m["received_by"], m["received_at_utc"], m["description"])
            conn.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(evidence_id) DO NOTHING", values)
            if conn.execute("SELECT * FROM evidence WHERE evidence_id=?", (identity,)).fetchone() != values:
                raise ValueError("Conflicting evidence metadata")
            conn.execute("UPDATE acquisitions SET state='STORED' WHERE id=? AND state='PENDING'", (identity,))
        block = create_block(self.ledger, [m], m["received_by"], key(), registration_retry=True)
        self._custody(m, block["block_id"])
        with sqlite3.connect(self.db) as conn:
            conn.execute("UPDATE acquisitions SET state='REGISTERED', block_id=? WHERE id=?",
                         (block["block_id"], identity))

    def _custody(self, manifest, block_id):
        if not verify_blockchain(self.ledger)["valid"]:
            raise ValueError("Invalid custody chain")
        with sqlite3.connect(self.ledger) as conn:
            found = conn.execute("""SELECT 1 FROM block_records JOIN blocks USING(block_number)
                WHERE block_id=? AND record_json=?""", (block_id, canonical_json(manifest).decode())).fetchone()
        if not found:
            raise ValueError("Missing matching custody registration")

    def ingest(self, case, identity, kind, zone=None, *, options=None):
        op = self.operation(case, identity)
        if op["state"] != "REGISTERED" or (kind not in PARSERS and kind not in NATIVE):
            raise ValueError("Registered acquisition and supported source type required")
        m = json.loads(op["manifest"])
        if kind in NATIVE and m["size_bytes"]>MAX_BYTES:
            raise ValueError("Native source outside byte limits")
        config = dict(parser=NATIVE.get(kind, VERSION), source_type=kind, timezone=zone)
        if kind in NATIVE:
            config["options"] = {} if options is None else options
        elif options is not None:
            raise ValueError("CSV does not accept native options")
        recipe = json.dumps(config, sort_keys=True)
        with sqlite3.connect(self.db) as conn:
            updated = conn.execute("""UPDATE acquisitions SET recipe=?, ingestion='PENDING'
                WHERE id=? AND (recipe IS NULL OR recipe=? OR ingestion='INVALID')""", (recipe, identity, recipe))
            if not updated.rowcount:
                raise ValueError("Conflicting ingestion recipe")
        self._custody(m, op["block_id"])
        data, _ = self._verified_bytes(m)
        try:
            events = derive_events(data, m, json.loads(recipe))
        except (ValueError, LookupError, csv.Error):
            with sqlite3.connect(self.db) as conn:
                conn.execute("UPDATE acquisitions SET ingestion='INVALID' WHERE id=? AND recipe=?", (identity, recipe))
            raise
        count = save_events(self.events, events, acquisition=m)
        with sqlite3.connect(self.db) as conn:
            conn.execute("UPDATE acquisitions SET ingestion='COMPLETE' WHERE id=?", (identity,))
        return count



def derive_events(data, manifest, recipe):
    """Derive the same events during ingestion and independent replay."""
    if isinstance(recipe,dict) and isinstance(recipe.get("source_type"),str) and recipe["source_type"] in NATIVE:
        return derive_native(data, manifest, recipe, sha256_bytes)
    if set(recipe) != {"parser", "source_type", "timezone"} or recipe["parser"] != VERSION:
        raise ValueError("Untrusted parser recipe")
    kind, zone = recipe["source_type"], recipe["timezone"]
    if kind not in PARSERS or (zone is not None and not isinstance(zone, str)):
        raise ValueError("Invalid parser configuration")
    m = manifest
    case, identity = m["case_id"], m["evidence_id"]
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "verified.csv"
        source.write_bytes(data)
        events = PARSERS[kind](source, case, zone)
    if not events:
        raise ValueError("No CSV records")
    for event in events:
        row = json.loads(event["details_json"])
        event.update(source_filename=m["filename"], source_evidence_id=identity)
        event["event_id"] = sha256_bytes(json.dumps(
            [case, identity, kind, VERSION, event["source_row"]]).encode())
        stamp = event["original_timestamp"].strip()
        clock = re.search(r"[ T](\d{2}:\d{2})(:\d{2})?(?:[.,](\d+))?", stamp)
        if not clock:
            raise ValueError("Timestamp must include a time of day")
        if clock[3] and len(clock[3]) > 6:
            raise ValueError("Sub-microsecond source precision is unsupported")
        precision = ("fraction-" + str(len(clock[3])) if clock[3] else
                     "second" if clock[2] else "minute")
        provenance = dict(sha256=m["sha256"], parser=VERSION, timezone=zone,
                          timestamp_precision=precision, logical_record=event["source_row"],
                          source_type=kind)
        if kind == "UPI":
            raw = row["amount"].strip()
            if not re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,2})?", raw):
                raise ValueError("Expected nonnegative amount with at most two decimal places")
            currency = row.get("currency", "INR").strip().upper()
            if currency != "INR":
                raise ValueError("UPI parser supports INR only")
            provenance.update(amount_minor=int(Decimal(raw) * 100), currency=currency)
        event["provenance"] = provenance
    return events
