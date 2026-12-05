import copy
import json
from pathlib import Path
import subprocess
import sys
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from case_registry import create_case
from ingestors.native import MAX_BYTES, derive_native
from reports.bound_proof import LEGACY_HASHES, LEGACY_SCHEMA, export_bundle, freeze, replay_bundle
from reports.proof_support import finding_stage, proof_support
from vault.evidence_vault import sha256_bytes
from vault.registration import Foundation

LOG=b'<86>1 2026-01-01T08:02:00.125+01:00 host sshd 3 - - user authentication message\n'
CHAT=b'[01/01/2026, 07:00] fictional: hello\r\ncontinued\r\n[01/01/2026, 07:01] Group created\r\n'
ROW='{"timestamp":"2026-01-01T07:01:30Z","event_type":"ACCESS","message":"opened"}'


@pytest.fixture
def case(tmp_path):
    f=Foundation(tmp_path/"meta",tmp_path/"store",tmp_path/"ledger",tmp_path/"events")
    return f,create_case(f.db,"native fixtures"),Ed25519PrivateKey.generate()


def acquire(f,c,key,kind,data,zone=None,**options):
    identity=f.register(c,kind,data,"Test examiner","",lambda:key,str(uuid.uuid4()))
    count=f.ingest(c,identity,kind,zone,**options)
    assert f.ingest(c,identity,kind,zone,**options)==count
    return identity


def test_native_reconstruction_cli_and_tampering(case,tmp_path):
    f,c,key=case
    acquire(f,c,key,"WHATSAPP",CHAT,"UTC",options={"locale":"DMY"})
    acquire(f,c,key,"JSON",("["+ROW+"]").encode())
    acquire(f,c,key,"JSONL",(ROW+"\n").encode())
    acquire(f,c,key,"AUTH_SYSLOG",LOG)
    probe=dict(type="TIME_ORDER",first_event_id="0"*64,second_event_id="1"*64)
    _,manifest=freeze(f,c,probe)
    assert len(manifest["snapshot"])==5
    by_type={e["source_type"]:e for e in manifest["snapshot"] if e["actor"] or e["source_type"]!="WHATSAPP"}
    chat=by_type["WHATSAPP"]
    log=by_type["AUTH_SYSLOG"]
    loc=chat["provenance"]["locator"]
    assert CHAT[loc["byte_start"]:loc["byte_end"]].endswith(b"continued\r\n")
    assert chat["actor"]=="fictional" and chat["message"]=="hello\ncontinued"
    assert by_type["JSON"]["provenance"]["locator"]=={"json_pointer":"/0"}
    assert log["event_time_utc"]=="2026-01-01T07:02:00.125000+00:00"
    assert log["provenance"]["timestamp_precision"]=="fraction-3" and log["actor"] is None
    claim=dict(type="TIME_ORDER",first_event_id=chat["event_id"],second_event_id=log["event_id"])
    decision,manifest=freeze(f,c,claim)
    assert decision["status"]=="VERIFIED"
    pub=key.public_key().public_bytes_raw()
    path=tmp_path/"native.ptbundle"
    export_bundle(path,manifest,key)
    script=Path("replay_bundle.py").resolve()
    result=subprocess.run([sys.executable,str(script),str(path),"--trusted-key",pub.hex(),"--support"],
                          cwd=tmp_path,check=True,capture_output=True)
    assert json.loads(result.stdout)["finding_stage"]=="REPLAY_BACKED_FINDING"
    for i,change in enumerate((
        lambda m:m["sources"][0].update(bytes_base64="eA=="),
        lambda m:m["sources"][0].pop("bytes_base64"),
        lambda m:m["sources"][0]["recipe"].update(parser="injected-v99"),
        lambda m:next(s for s in m["sources"] if s["recipe"]["source_type"]=="WHATSAPP")["recipe"].update(options={"locale":"MDY"}),
        lambda m:m["snapshot"][0]["provenance"]["locator"].update(byte_start=800),
        lambda m:m["snapshot"][0].update(message="edited"),
        lambda m:m["sources"][0]["registration"].update(case_id=str(uuid.uuid4())),
    )):
        altered=copy.deepcopy(manifest)
        change(altered)
        p=tmp_path/f"altered-{i}"
        export_bundle(p,altered,key)
        with pytest.raises(ValueError):
            replay_bundle(p,trusted_key=pub)


@pytest.mark.parametrize("kind,data,zone,options",[
    ("JSON",b'[{"a":1,"a":2}]',None,{}),
    ("JSON",b'['*20+b']'*20,None,{}),
    ("JSONL",b'{' ,None,{}),
    ("JSON",b' '* (MAX_BYTES+1),None,{}),
    ("JSONL",(ROW.replace("Z","-00:00")+"\n").encode(),None,{}),
    ("WHATSAPP",CHAT,None,{"locale":"DMY"}),
    ("WHATSAPP",CHAT,"UTC",{}),
    ("AUTH_SYSLOG",b"Dec 10 06:55:46 host sshd[1]: rejected\n",None,{}),
],ids=["duplicate","depth","malformed","size","unknown-offset","missing-zone","missing-locale","legacy-syslog"])
def test_native_rejects_bad_or_unbounded_inputs(kind,data,zone,options):
    from ingestors.native import NATIVE
    m=dict(case_id="case",evidence_id="id",filename="file",sha256=sha256_bytes(data))
    with pytest.raises(ValueError):
        derive_native(data,m,dict(parser=NATIVE[kind],source_type=kind,timezone=zone,options=options),sha256_bytes)


def test_csv_historical_replay_and_anchor_role(case,tmp_path):
    f,c,key=case
    acquire(f,c,key,"CDR",b"timestamp,caller,receiver,duration_seconds,call_id\n2026-01-01T07:00:00Z,a,b,12,c\n")
    acquire(f,c,key,"UPI",b"timestamp,sender,receiver,amount,status,transaction_id\n2026-01-01T07:01:00Z,b,a,1.25,SUCCESS,t\n")
    _,m=freeze(f,c,dict(type="TIME_ORDER",first_event_id="0"*64,second_event_id="1"*64))
    anchor=next(e["event_id"] for e in m["snapshot"] if e["source_type"]=="UPI")
    claim=dict(type="CALL_BEFORE",party_a="a",party_b="b",direction="A_TO_B",anchor_event_id=anchor)
    result,m=freeze(f,c,claim)
    m["schema"]=LEGACY_SCHEMA
    m["identities"]["source_sha256"]=LEGACY_HASHES
    p=tmp_path/"legacy.ptbundle"
    export_bundle(p,m,key)
    assert replay_bundle(p,trusted_key=key.public_key().public_bytes_raw())==result
    roles={r["reference"]["source"]:r["roles"] for r in proof_support(claim,result,m["snapshot"])}
    assert roles=={"CDR":["support"],"UPI":["claim_binding:anchor_event_id"]}
    assert finding_stage({"status":"INSUFFICIENT"},True)=="SUBMITTED_NONPOSITIVE"

def test_mixed_source_conflict_and_vault_tampering(case):
    f,c,key=case
    acquire(f,c,key,"JSONL",(ROW+"\n").encode())
    identity=acquire(f,c,key,"UPI",b"timestamp,sender,receiver,amount,status,transaction_id\n"
                     b"2026-01-01T07:00:00Z,a,b,1.25,SUCCESS,t\n"
                     b"2026-01-01T07:00:00Z,a,b,1.25,FAILED,t\n")
    claim=dict(type="TRANSFER",sender="a",receiver="b",amount_minor=125,currency="INR",
               status="SUCCESS",transaction_id="t")
    result,manifest=freeze(f,c,claim)
    assert result["status"]=="CONFLICTING" and manifest["schema"]=="prooftrail.bundle.v3"
    operation=f.operation(c,identity)
    _,stored=f._verified_bytes(json.loads(operation["manifest"]))
    stored.chmod(0o600)
    stored.write_bytes(b"modified")
    result,manifest=freeze(f,c,claim)
    assert result["status"]=="INTEGRITY_FAILED" and manifest is None
