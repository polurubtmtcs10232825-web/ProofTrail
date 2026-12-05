import json
import sqlite3
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from case_registry import create_case
from vault.blockchain_ledger import compare_checkpoint,registration_checkpoint
from vault.custody import Custody


class Crash(BaseException):
    pass


@pytest.mark.parametrize("point,expected,count",[
    ("after_intent","INTERRUPTED",0),("after_action","INTERRUPTED",1),
    ("after_outcome","COMPLETED",1),("after_append","COMPLETED",1),
    ("after_completion","COMPLETED",1),
])
def test_custody_faults(tmp_path,point,expected,count):
    ledger=tmp_path/"ledger"
    j=Custody(ledger)
    case=create_case(tmp_path/"meta","fault test")
    key=Ed25519PrivateKey.generate()
    op=str(uuid.uuid4())
    calls=[]
    def work():
        calls.append(1)
        return "returned","test action",b"artifact"
    def fault(stage):
        if stage==point:
            raise Crash()
    with pytest.raises(Crash):
        j.run(case,"examiner",key,op,"PROOF_EXPORT",[],work,fault=fault)
    j.recover(case,key,mark_interrupted=True)
    assert j.run(case,"examiner",key,op,"PROOF_EXPORT",[],work)[0] is None
    assert len(calls)==count
    head=registration_checkpoint(ledger)
    assert head["block_count"]==1
    assert compare_checkpoint(ledger,head)==head
    with sqlite3.connect(ledger) as db:
        record=json.loads(db.execute("SELECT record_json FROM block_records").fetchone()[0])
    assert record["status"]==expected
    assert bool(record["artifact_sha256"])==(expected=="COMPLETED")
    with pytest.raises(ValueError,match="shortened"):
        compare_checkpoint(tmp_path/"older",head)

def test_failed_action_and_recovery_key(tmp_path):
    ledger=tmp_path/"ledger"
    j=Custody(ledger)
    case=create_case(tmp_path/"meta","failed action")
    key=Ed25519PrivateKey.generate()
    op=str(uuid.uuid4())
    def work():
        raise OSError("simulated action error")
    with pytest.raises(OSError):
        j.run(case,"examiner",key,op,"INGEST",[],work)
    with pytest.raises(ValueError):
        j.run(case,"examiner",Ed25519PrivateKey.generate(),op,"INGEST",[],work)
    with sqlite3.connect(ledger) as db:
        record=json.loads(db.execute("SELECT record_json FROM block_records").fetchone()[0])
    assert record["status"]=="FAILED" and record["artifact_sha256"] is None
