import json
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ai_assistant.gated import capture
from ai_assistant.scoped import run_scope
from ai_assistant.patterns import transfer_paths
from case_registry import create_case
from vault.registration import Foundation


@pytest.fixture
def capture_case(tmp_path):
    f=Foundation(tmp_path/"meta",tmp_path/"vault",tmp_path/"ledger",tmp_path/"events")
    case=create_case(f.db,"Phase 6")
    key=Ed25519PrivateKey.generate()
    evidence=(b"timestamp,sender,receiver,amount,status,transaction_id\n"
              b"2026-02-01T12:00:00Z,a,b,1.25,SUCCESS,t1\n"
              b"2026-02-01T12:01:00Z,b,c,1.25,SUCCESS,t2\n"
              b"2026-02-01T12:02:00Z,c,a,1.25,SUCCESS,t3\n")
    eid=f.register(case,"upi.csv",evidence,"Synthetic","",lambda:key,str(uuid.uuid4()))
    f.ingest(case,eid,"UPI")
    return capture(f,case)


def scope(snapshot):
    return dict(case_id=snapshot["case_id"],operation="DISCOVER",
                claim=dict(type="TRANSFER",sender="a",receiver="b",currency="INR",
                           amount_minor=125,status="SUCCESS",transaction_id="t1"))


def test_unavailable_model_and_circular_leads(capture_case):
    def unavailable(*_):
        raise TimeoutError("Offline")
    result=run_scope(capture_case,scope(capture_case),"COMBINED","t1 payment dikhao",transport=unavailable)
    assert result["model_error"]=="Offline"
    assert result["proposals"][0]["decision"]["status"]=="VERIFIED"
    paths=transfer_paths(capture_case["snapshot"])
    assert any(p["kind"]=="CIRCULAR_PATH" for p in paths)
    assert all(p["status"]=="UNVERIFIED_LEAD" for p in paths)


def test_foreign_and_missing_references(capture_case):
    typed=scope(capture_case)
    with pytest.raises(ValueError,match="different case"):
        run_scope(capture_case,dict(typed,case_id=str(uuid.uuid4())),"DETERMINISTIC")
    del typed["claim"]["transaction_id"]
    typed["claim"]["event_id"]="a"*64
    with pytest.raises(ValueError,match="missing"):
        run_scope(capture_case,typed,"DETERMINISTIC")


def test_model_scope_manipulation_and_merge(capture_case):
    typed=scope(capture_case)
    event=next(e for e in capture_case["snapshot"] if json.loads(e["details_json"])["transaction_id"]=="t1")
    def respond(*_):
        return json.dumps(dict(narrative="",proposals=[
            dict(claim=dict(typed["claim"],amount_minor=126),references=[event["event_id"]]),
            dict(claim=dict(typed["claim"],status="FAILED"),references=[event["event_id"]]),
            dict(claim=typed["claim"],references=[event["event_id"]]),
        ]))
    run=run_scope(capture_case,typed,"COMBINED","t1 SUCCESS",transport=respond)
    assert len(run["proposals"])==1 and len(run["rejected"])==2
    assert run["proposals"][0]["origins"]==["scoped-discovery-v1","ai"]
