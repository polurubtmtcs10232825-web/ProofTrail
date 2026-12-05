from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import os
import subprocess
import sys
from threading import Event
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from ai_assistant.graph_planner import execute_plan
from benchmark.graph_dev import fixture
from case_registry import create_case
from reports.compositional import graph,manifest,replay_isolated
from vault.blockchain_ledger import registration_checkpoint
from vault.custody import Custody


def test_conjunction_independent_oracle(tmp_path):
    snapshot,ids,_=fixture(tmp_path)
    events=snapshot["snapshot"]
    claims=[
        ("VERIFIED",ids[:2]),
        ("REFUTED",ids[:2][::-1]),
        ("INSUFFICIENT",[ids[0],"3"*64]),
        ("INVALID",[ids[0],"bad"]),
    ]
    # A conflicting second acquisition of the final transfer.
    last=next(e for e in events if e["event_id"]==ids[-1])
    conflict=dict(last,event_id="f"*64,provenance=dict(last["provenance"],amount_minor=201))
    events=events+[conflict]
    claims.append(("CONFLICTING",[ids[1],ids[-1]]))
    for pair in product(claims,repeat=2):
        expected=next(label for label in ("INVALID","CONFLICTING","REFUTED","INSUFFICIENT","VERIFIED")
                      if any(label==status for status,_ in pair))
        children=[dict(type="TIME_ORDER",first_event_id=pair_ids[0],second_event_id=pair_ids[1])
                  for _,pair_ids in pair]
        g=graph(snapshot["case_id"],dict(type="COMPOSITE_CLAIM",children=children),events)
        root=g["nodes"][g["root"]]
        assert root["status"]==expected
        assert {g["nodes"][k]["status"] for k in root["dependencies"]}=={status for status,_ in pair}


def test_preparse_source_budget_and_mid_parse_event_limit():
    import base64
    from ingestors.budgets import DECODED_BYTES
    from reports.bound_proof import digest,rebuild
    case=str(uuid.uuid4())
    with pytest.raises(ValueError,match="source budget"):
        rebuild(case,[dict(registration={"size_bytes":DECODED_BYTES+1},bytes_base64="")],bounded=True)
    raw=b"timestamp,caller,receiver,duration_seconds\n"+b"2026-01-01T08:00:00Z,a,b,2\n"*2001
    m=dict(case_id=case,filename="cdr.csv",size_bytes=len(raw),sha256=digest(raw),
           evidence_id="EV-"+"A"*32,action="EVIDENCE_REGISTERED")
    with pytest.raises(ValueError,match="Cumulative event"):
        rebuild(case,[dict(registration=m,bytes_base64=base64.b64encode(raw).decode(),
                           recipe=dict(parser="csv-v1",source_type="CDR",timezone=None))],bounded=True)


def test_plan_prevalidates_and_never_falls_back(tmp_path):
    snap,ids,_=fixture(tmp_path)
    claim=dict(type="EVENT_SEQUENCE",event_ids=ids)
    for raw in ('["search","search","submit"]','["submit","search"]','["path","submit"]','["search"]'):
        result=execute_plan(snap,ids,claim,"test",transport=lambda *a,**kw:'{"steps":'+raw+'}')
        assert result["status"]=="REFUSED" and not result["trace"] and result["candidate"] is None
    result=execute_plan(snap,ids,claim,"test",transport=lambda *a,**kw:'{"steps":["temporal","submit"]}')
    assert result["candidate"]==claim and result["status"]=="COMPLETED"
    assert len(result["trace"])==2 and all(r["accepted"] for r in result["trace"])


def test_custody_concurrent_retries(tmp_path):
    ledger=tmp_path/"ledger"
    case=create_case(tmp_path/"meta","test")
    journal=Custody(ledger)
    key=Ed25519PrivateKey.generate()
    op=str(uuid.uuid4())
    entered,release=Event(),Event()
    calls=[]
    def work():
        calls.append(1)
        entered.set()
        assert release.wait(5)
        return 8,"success",b"result"

    def run(sha):
        return journal.run(case,"test",key,op,"INGEST",[],work,request_sha256=sha)
    with ThreadPoolExecutor(max_workers=3) as pool:
        async_run=pool.submit(run,"a"*64)
        assert entered.wait(5)
        for sha,reason in (("a"*64,"unknown"),("b"*64,"reused")):
            with pytest.raises(ValueError,match=reason):
                run(sha)
        release.set()
        value,receipt=async_run.result(timeout=5)
        futures=[pool.submit(run,"a"*64) for _ in range(3)]
        assert all(f.result(timeout=5)[1]["block_id"]==receipt["block_id"] for f in futures)
    assert calls==[1] and value==8 and registration_checkpoint(ledger)["block_count"]==1


@pytest.mark.parametrize("stop,expected",[("after_action","INTERRUPTED"),("after_outcome","COMPLETED")])
def test_process_death_custody(tmp_path,stop,expected):
    import json,sqlite3
    ledger=tmp_path/"ledger"
    journal=Custody(ledger)
    case=create_case(tmp_path/"meta","test")
    key=Ed25519PrivateKey.generate()
    seed=key.private_bytes_raw().hex()
    code="""import os,sys
from pathlib import Path
from vault.custody import Custody
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
ledger,case,op,stop,key=sys.argv[1:]
def work():
    Path(ledger+'.effect').write_text('done')
    return 1,'completed',b'bytes'
def fault(stage):
    if stop==stage:
        os._exit(77)
Custody(Path(ledger)).run(case,'test',Ed25519PrivateKey.from_private_bytes(bytes.fromhex(key)),op,'INGEST',[],work,fault=fault)
"""
    op=str(uuid.uuid4())
    proc=subprocess.run([sys.executable,"-c",code,str(ledger),case,op,stop,seed],timeout=10)
    assert proc.returncode==77 and Path(str(ledger)+".effect").exists()
    journal.recover(case,key,mark_interrupted=True)
    with sqlite3.connect(ledger) as db:
        rec=json.loads(db.execute("SELECT record_json FROM block_records").fetchone()[0])
    assert rec["status"]==expected

def test_disconnected_and_duplicate_dependencies(tmp_path):
    from reports.compositional import assemble,replay
    from reports.bound_proof import canonical,digest,export_bundle
    snap,ids,key=fixture(tmp_path)
    c=dict(type="EVENT_SEQUENCE",event_ids=ids)
    m=assemble(snap["case_id"],c,snap["sources"],0)
    root=m["graph"]["nodes"][m["graph"]["root"]]
    root["dependencies"].append(root["dependencies"][0])
    p=tmp_path/"duplicates"
    export_bundle(p,m,key)
    with pytest.raises(ValueError,match="dependency"):
        replay(p,trusted_key=key.public_key().public_bytes_raw())
    root["dependencies"].pop()
    orphan=dict(root,claim=dict(type="EVENT_SEQUENCE",event_ids=ids[::-1]),dependencies=[])
    m["graph"]["nodes"][digest(canonical(orphan["claim"]))]=orphan
    p=tmp_path/"orphan"
    export_bundle(p,m,key)
    with pytest.raises(ValueError,match="Disconnected"):
        replay(p,trusted_key=key.public_key().public_bytes_raw())
