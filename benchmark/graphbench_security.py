"""Disposable proof mutation controls with explicit authentication assumptions."""
import base64
import copy
import json
from pathlib import Path
import tempfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from benchmark.graph_dev import fixture
from reports.bound_proof import canonical,digest,export_bundle,unique_object
from reports.compositional import assemble,replay


def controls(root):
    snapshot,ids,key=fixture(root)
    case=snapshot["case_id"]
    claim=dict(type="EVENT_SEQUENCE",event_ids=ids)
    m=assemble(case,claim,snapshot["sources"],0)
    pub=key.public_key().public_bytes_raw()
    path=root/"baseline.ptbundle"
    sha=export_bundle(path,m,key)
    rows=[]
    def trial(name,path,*,trusted=pub,expected=None,accept=False,attacker):
        try:
            replay(path,trusted_key=trusted,expected_digest=expected)
        except ValueError as exc:
            observed=False
            reason=str(exc)
        else:
            observed=True
            reason="Replay accepted"
        rows.append(dict(control=name,attacker=attacker,expected_accept=accept,accepted=observed,detail=reason))
        assert observed==accept,(name,reason)
    trial("baseline",path,expected=sha,accept=True,attacker="none")
    trial("wrong-key",path,trusted=b"x"*32,attacker="different trust input")
    trial("wrong-digest",path,expected="0"*64,attacker="different trust input")
    env=json.loads(path.read_bytes(),object_pairs_hook=unique_object)
    bad=root/"auth.json"
    env["signature"]="00"*64
    bad.write_bytes(canonical(env))
    trial("bad-signature",bad,attacker="no signing key")
    env=json.loads(path.read_bytes(),object_pairs_hook=unique_object)
    env["manifest"]["legacy_count"]=1
    bad.write_bytes(canonical(env))
    trial("unsigned-manifest-mutation",bad,attacker="no signing key")
    bad.write_bytes(b'{"manifest":{')
    trial("malformed-json",bad,attacker="no signing key")
    with bad.open("wb") as f:
        from ingestors.budgets import GRAPH_BYTES
        f.seek(GRAPH_BYTES)
        f.write(b"x")
    trial("oversized",bad,attacker="no signing key")
    parent=m["graph"]["root"]
    child=m["graph"]["nodes"][parent]["dependencies"][0]
    def change_source(v,old,new,repair):
        source=next(s for s in v["sources"] if s["recipe"]["source_type"]=="UPI")
        raw=base64.b64decode(source["bytes_base64"]).replace(old,new)
        source["bytes_base64"]=base64.b64encode(raw).decode()
        if repair:
            source["registration"].update(sha256=digest(raw),size_bytes=len(raw))
    for name,change in {
        "source-bytes":lambda v:change_source(v,b"2.00",b"4.00",False),
        "timestamp":lambda v:change_source(v,b"09:01:00",b"09:04:00",True),
        "amount":lambda v:change_source(v,b"2.00",b"4.00",True),
        "recipe":lambda v:v["sources"][0]["recipe"].update(timezone="Asia/Kolkata"),
        "parser-version":lambda v:v["sources"][0]["recipe"].update(parser="unknown"),
        "locator":lambda v:v["graph"]["nodes"][child]["records"][0]["reference"].update(logical_record=999),
        "snapshot":lambda v:v.update(snapshot_sha256="0"*64),
        "case":lambda v:v.update(case_id="9dc5b82d-2580-4df2-8f14-8efa2cb3e718"),
        "child-verdict":lambda v:v["graph"]["nodes"][child].update(status="REFUTED"),
        "missing-dependency":lambda v:v["graph"]["nodes"].pop(child),
        "duplicate-dependency":lambda v:v["graph"]["nodes"][parent]["dependencies"].append(child),
        "cycle":lambda v:v["graph"]["nodes"][child]["dependencies"].append(parent),
        "disconnected":lambda v:v["graph"]["nodes"][parent]["dependencies"].remove(child),
    }.items():
        edited=copy.deepcopy(m)
        change(edited)
        edited_path=root/(name+".ptbundle")
        export_bundle(edited_path,edited,key)
        trial(name,edited_path,attacker="trusted signer, inconsistent content")
    new=copy.deepcopy(m)
    change_source(new,b"2.00",b"4.00",True)
    rebuilt=assemble(case,claim,new["sources"],0)
    author=Ed25519PrivateKey.generate()
    new_path=root/"reauthored.ptbundle"
    export_bundle(new_path,rebuilt,author)
    trial("reauthored-old-trust",new_path,attacker="different valid signer, original trust policy")
    trial("reauthored-new-trust",new_path,trusted=author.public_key().public_bytes_raw(),
          accept=True,attacker="different valid signer, explicitly changed trust policy")
    from ai_assistant.graph_planner import execute_plan
    out=execute_plan(snapshot,ids[:1],claim,"test",
        transport=lambda *a,**kw:'{"steps":["submit"]}')
    assert out["candidate"] is None
    rows.append(dict(control="planner-scope-expansion",attacker="model proposes submission outside record authorization",
                     expected_accept=False,accepted=False,detail=out.get("error","scope refusal")))
    return rows


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("output",type=Path)
    args=p.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        results=controls(Path(t))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("x") as f:
        json.dump(results,f,indent=2)
    print(len(results),sum(r["accepted"] for r in results))
