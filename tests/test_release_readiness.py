import json
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from vault.blockchain_ledger import attest,registration_checkpoint,compare_checkpoint
from case_registry import create_case
from benchmark.neuro_ui import seed
from ai_assistant.gated import capture
from ai_assistant.interpretation import interpret
from graphs.associations import associations
from vault.registration import Foundation


def test_lifecycle_retry_and_trusted_checkpoint(tmp_path):
    ledger=tmp_path/"ledger"
    case=create_case(tmp_path/"meta","Test")
    key=Ed25519PrivateKey.generate()
    op=str(uuid.uuid4())
    genesis=registration_checkpoint(ledger)
    args=(ledger,key,case,"Examiner",op,"REVIEW",["acq"],"reviewed","a"*64)
    first=attest(*args)
    assert attest(*args)["block_hash"]==first["block_hash"]
    head=compare_checkpoint(ledger,genesis)
    assert head["block_count"]==1
    with pytest.raises(ValueError,match="already used"):
        attest(*args[:-1],"b"*64)
    with pytest.raises(ValueError,match="shortened"):
        compare_checkpoint(tmp_path/"older",head)


def test_interpretation_is_advisory_and_associations_have_locators(tmp_path):
    case=seed(tmp_path)
    f=Foundation(tmp_path/"prooftrail.sqlite3",tmp_path/"vault",tmp_path/"prooftrail_blockchain.sqlite3",tmp_path/"events.sqlite3")
    snap=capture(f,case)
    result=interpret(snap,"demo SUCCESS check karo","keyword")
    assert result["state"]=="NEEDS_EXAMINER" and result["scope"]["claim"]["transaction_id"]=="demo"
    assert interpret(snap,"check karo","keyword")["scope"] is None
    assert all(x["state"]=="candidate" and len(x["references"])>1 for x in associations(snap))
    with pytest.raises(ValueError):
        interpret(snap,"demo","gemma",lambda *_:json.dumps(dict(operation="VERIFY",claim={"type":"TIME_ORDER"})))
