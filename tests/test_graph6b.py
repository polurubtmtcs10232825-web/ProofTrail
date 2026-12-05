import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest
from benchmark.graph_dev import fixture
from reports.compositional import assemble,graph,replay
from reports.bound_proof import export_bundle
from ai_assistant.graph_planner import plan


def test_graph_and_independent_cli(tmp_path):
    s,ids,key=fixture(tmp_path)
    seq=dict(type="EVENT_SEQUENCE",event_ids=ids)
    corr=dict(type="TEMPORAL_CORRELATION",event_ids=ids[:2],within_ms=61000)
    transfers=[dict(type="TRANSFER",event_id=i,sender=a,receiver=b,currency="INR",amount_minor=200,status="SUCCESS")
               for i,a,b in zip(ids[1:],"ab","bc",strict=True)]
    path=dict(type="TRANSACTION_PATH",transfers=transfers)
    def make(children):
        return assemble(s["case_id"],dict(type="COMPOSITE_CLAIM",children=children),s["sources"],0)
    m=make([seq,corr,path])
    assert m==make([path,corr,seq,seq])
    p=tmp_path/"proof"
    pub=key.public_key().public_bytes_raw()
    export_bundle(p,m,key)
    result=subprocess.run([sys.executable,str(Path("replay_bundle.py").resolve()),str(p),"--trusted-key",pub.hex(),"--graph"],
                          cwd=tmp_path,check=True,capture_output=True)
    g=json.loads(result.stdout)
    assert g["nodes"][g["root"]]["status"]=="VERIFIED"
    for i,mutate in enumerate([
        lambda m:m["graph"]["nodes"].pop(m["graph"]["root"]),
        lambda m:m["graph"]["nodes"][g["root"]]["dependencies"].append(g["root"]),
        lambda m:m["graph"]["nodes"][g["root"]].update(status="REFUTED"),
        lambda m:m.update(snapshot_sha256="bad"), lambda m:m.update(case_id=s["snapshot"][0]["event_id"]),
        lambda m:m.update(policy="other"),
    ]):
        bad=copy.deepcopy(m)
        mutate(bad)
        target=tmp_path/str(i)
        export_bundle(target,bad,key)
        with pytest.raises(ValueError):
            replay(target,trusted_key=pub)
    with pytest.raises(ValueError):
        replay(p,trusted_key=b"0"*32)


def test_interval_and_planner(tmp_path):
    s,ids,key=fixture(tmp_path)
    for ms,expected in [(58000,"REFUTED"),(60000,"INSUFFICIENT"),(61000,"VERIFIED")]:
        c=dict(type="TEMPORAL_CORRELATION",event_ids=ids[:2],within_ms=ms)
        g=graph(s["case_id"],c,s["snapshot"])
        assert g["nodes"][g["root"]]["status"]==expected
    for raw in ('{}','{"tool":"submit","sql":"no"}','{"tool":"other"}','{"tool":"path"}'):
        assert not plan(s,ids,c,"test",transport=lambda *a,**kw:raw)["trace"][0]["accepted"]
    with pytest.raises(ValueError):
        plan(s,ids[:1],c,"test")
    def offline(*a,**kw):
        raise OSError("offline")
    assert plan(s,ids,c,"test",transport=offline)["candidate"] is None
    assert len(plan(s,ids,c,"test",transport=lambda *a,**kw:'{"tool":"search"}')["trace"])==3

def test_source_semantics_and_graph_limits(tmp_path):
    s,ids,key=fixture(tmp_path)
    events=s["snapshot"]
    first=next(e for e in events if e["event_id"]==ids[1])
    duplicate=dict(first,event_id="f"*64)
    claim=dict(type="TIME_ORDER",first_event_id=ids[0],second_event_id=ids[1])
    def verdict(claim,rows):
        g=graph(s["case_id"],claim,rows)
        return g["nodes"][g["root"]]["status"]
    assert verdict(claim,events+[duplicate])=="VERIFIED"
    conflicting=dict(duplicate,provenance=dict(duplicate["provenance"],amount_minor=201))
    assert verdict(dict(type="COMPOSITE_CLAIM",children=[claim]),events+[conflicting])=="CONFLICTING"
    assert verdict(dict(claim,second_event_id="9"*64),events)=="INSUFFICIENT"
    assert verdict(dict(claim,clock_uncertainty_ms=60000),events)=="INSUFFICIENT"
    for _ in range(5):
        claim=dict(type="COMPOSITE_CLAIM",children=[claim])
    with pytest.raises(ValueError):
        graph(s["case_id"],claim,events)
    with pytest.raises(ValueError):
        graph(s["case_id"],dict(type="EVENT_SEQUENCE",event_ids=ids*5),events)


def test_reauthored_source_requires_separate_trust(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from reports.bound_proof import digest
    import base64
    s,ids,key=fixture(tmp_path)
    seq=dict(type="EVENT_SEQUENCE",event_ids=ids)
    m=assemble(s["case_id"],seq,s["sources"],0)
    other=Ed25519PrivateKey.generate()
    source=next(x for x in m["sources"] if x["recipe"]["source_type"]=="UPI")
    old=base64.b64decode(source["bytes_base64"])
    changed=old.replace(b"2.00",b"3.00").replace(b"09:01:00",b"09:03:00")
    source["bytes_base64"]=base64.b64encode(changed).decode()
    source["registration"]["sha256"]=digest(changed)
    p=tmp_path/"stale"
    export_bundle(p,m,other)
    with pytest.raises(ValueError):
        replay(p,trusted_key=other.public_key().public_bytes_raw())
    revised=assemble(s["case_id"],seq,m["sources"],0)
    p=tmp_path/"revised"
    export_bundle(p,revised,other)
    with pytest.raises(ValueError):
        replay(p,trusted_key=key.public_key().public_bytes_raw())
    g=replay(p,trusted_key=other.public_key().public_bytes_raw())
    assert g["nodes"][g["root"]]["status"]=="REFUTED"
