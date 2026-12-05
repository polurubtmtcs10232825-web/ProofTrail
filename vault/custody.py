"""Durable local custody intent and outcome protocol."""
import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone

from case_registry import require_case
from vault.blockchain_ledger import canonical_json, create_block, init_blockchain_db, verify_blockchain


def now():
    return datetime.now(timezone.utc).isoformat()


class Custody:
    ACTIONS={"REGISTER","INSPECT","INGEST","EXAMINE","REVIEW","PROOF_EXPORT","REPORT_EXPORT"}

    def __init__(self, ledger):
        self.ledger=ledger
        init_blockchain_db(ledger)
        with sqlite3.connect(ledger) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS custody_intents (
                id TEXT PRIMARY KEY, request TEXT NOT NULL, began TEXT NOT NULL,
                state TEXT NOT NULL, outcome TEXT, block_id TEXT)""")

    def _seal(self, operation, key, fault):
        with sqlite3.connect(self.ledger) as db:
            request,began,state,outcome,block_id=db.execute(
                "SELECT request,began,state,outcome,block_id FROM custody_intents WHERE id=?",
                (operation,)).fetchone()
        if state=="INITIATED":
            raise ValueError("Operation outcome is unknown; recover only after writers have stopped")
        intent=json.loads(request)
        if key.public_key().public_bytes_raw().hex()!=intent["signer"]:
            raise ValueError("Recovery requires the original signing identity")
        record=dict(schema="prooftrail.lifecycle.v1", operation_id=operation,
                    **{k:v for k,v in intent.items() if k not in ("actor","signer")},
                    actor=intent["actor"], initiated_at_utc=began, **json.loads(outcome))
        if not verify_blockchain(self.ledger)["valid"]:
            raise ValueError("Invalid custody chain")
        if block_id is not None:
            with sqlite3.connect(self.ledger) as db:
                exists=db.execute("SELECT 1 FROM blocks WHERE block_id=?",(block_id,)).fetchone()
            if not exists:
                raise ValueError("Recorded custody receipt is absent")
        block=create_block(self.ledger,[record],intent["actor"],key,lifecycle_retry=True)
        if block_id is not None and block_id!=block["block_id"]:
            raise ValueError("Custody receipt diverged")
        fault("after_append")
        with sqlite3.connect(self.ledger) as db:
            db.execute("UPDATE custody_intents SET state='SEALED',block_id=? WHERE id=?",
                       (block["block_id"],operation))
        fault("after_completion")
        return block

    def _outcome(self, operation, status, outcome, artifact):
        body=dict(status=status,outcome=outcome,finished_at_utc=now(),
                  artifact_sha256=hashlib.sha256(artifact).hexdigest() if artifact is not None else None)
        with sqlite3.connect(self.ledger) as db:
            result=db.execute("UPDATE custody_intents SET state='OUTCOME',outcome=? WHERE id=? AND state='INITIATED'",
                              (canonical_json(body).decode(),operation))
            if result.rowcount!=1:
                raise ValueError("Custody operation already has an outcome")

    def run(self, case, actor, key, operation, action, evidence, work, *, request_sha256=None, fault=lambda _: None):
        """Work returns value, outcome label, and exact bytes used for the artifact digest."""
        require_case(self.ledger,case)
        if action not in self.ACTIONS or str(uuid.UUID(operation))!=operation or not actor.strip():
            raise ValueError("Invalid custody request")
        request=dict(case_id=case,actor=actor.strip(),action=action,evidence=sorted(set(evidence)),
                     signer=key.public_key().public_bytes_raw().hex())
        if request_sha256 is not None:
            if not re.fullmatch(r'[0-9a-f]{64}',request_sha256):
                raise ValueError('Invalid request fingerprint')
            request['request_sha256']=request_sha256
        request=canonical_json(request).decode()
        with sqlite3.connect(self.ledger) as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT request,state FROM custody_intents WHERE id=?",(operation,)).fetchone()
            if row is None:
                db.execute("INSERT INTO custody_intents VALUES(?,?,?,'INITIATED',NULL,NULL)",(operation,request,now()))
            elif row[0]!=request:
                raise ValueError("Custody operation ID reused")
        if row is not None:
            return None,self._seal(operation,key,fault)
        fault("after_intent")
        try:
            result,outcome,artifact=work()
        except Exception:
            self._outcome(operation,"FAILED","Action raised an error; side effects may exist",None)
            self._seal(operation,key,fault)
            raise
        fault("after_action")
        self._outcome(operation,"COMPLETED",outcome,artifact)
        fault("after_outcome")
        return result,self._seal(operation,key,fault)

    def recover(self, case, key, *, mark_interrupted=False):
        """Call with writers stopped before marking unknown operations interrupted."""
        require_case(self.ledger,case)
        with sqlite3.connect(self.ledger) as db:
            rows=db.execute("SELECT id,request,state FROM custody_intents WHERE state!='SEALED'").fetchall()
        recovered=[]
        for operation,request,state in rows:
            intent=json.loads(request)
            if intent["case_id"]!=case:
                continue
            if key.public_key().public_bytes_raw().hex()!=intent["signer"]:
                raise ValueError("Recovery requires the original signing identity")
            if state=="INITIATED":
                if not mark_interrupted:
                    continue
                self._outcome(operation,"INTERRUPTED","Action completion unknown",None)
            recovered.append(self._seal(operation,key,lambda _: None))
        return recovered
