"""Bounded proof DAG over one source-reconstructed case."""
import json
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from ai_assistant.gated import capture
from ingestors.budgets import GRAPH_BYTES
from reports.bound_proof import NEW_SOURCE_PARSERS, V3_PHASE6B_HASHES, V3_PHASE6C_HASHES, canonical, digest, identities, rebuild, unique_object
from reports.proof_support import proof_support
from verify.typed_claims import bounds, case_uuid, normal, underlying, verify

PRIORITY=("INTEGRITY_FAILED","INVALID","UNSUPPORTED_TYPE","CONFLICTING","REFUTED","AMBIGUOUS","INSUFFICIENT","VERIFIED")


def graph(case, claim, events, legacy=0, *, legacy_operand_references=False):
    case_uuid(case)
    if len(events)>2000 or len(canonical(claim))>32768:
        raise ValueError('Graph input budget exceeded')
    by_id={e["event_id"]:e for e in events}
    if len(by_id)!=len(events) or any(e["case_id"]!=case for e in events):
        raise ValueError("Invalid case inventory")
    nodes={}
    visits=0

    def visit(c,depth):
        nonlocal visits
        visits+=1
        if visits>64 or depth>4 or not isinstance(c,dict):
            raise ValueError("Invalid graph shape or budget")
        kind=c.get("type")
        deps=[]
        records=[]
        skew=c.get("clock_uncertainty_ms",0)
        if type(skew)!=int or not 0<=skew<=86400000:
            raise ValueError("Invalid clock uncertainty")
        def fields(required, optional=()):
            if not set(required)<=c.keys()<=set(required)|set(optional):
                raise ValueError("Invalid graph fields")
        def bounded(items,minimum):
            if not isinstance(items,list) or not minimum<=len(items)<=8:
                raise ValueError("Invalid child count")
        def sequence(ids):
            bounded(ids,2)
            if not all(isinstance(i,str) for i in ids) or len(set(ids))!=len(ids):
                raise ValueError("Distinct exact event IDs required")
            for a,b in zip(ids,ids[1:]):
                deps.append(visit(dict(type="TIME_ORDER",first_event_id=a,second_event_id=b,
                                       clock_uncertainty_ms=skew),depth+1))
        if kind=="COMPOSITE_CLAIM":
            fields(("type","children"))
            bounded(c["children"],1)
            deps=sorted({visit(child,depth+1) for child in c["children"]})
            c=dict(type=kind,children=[nodes[k]["claim"] for k in deps])
        elif kind=="EVENT_SEQUENCE":
            fields(("type","event_ids"),("clock_uncertainty_ms",))
            sequence(c["event_ids"])
        elif kind=="TRANSACTION_PATH":
            fields(("type","transfers"),("clock_uncertainty_ms",))
            transfers=c["transfers"]
            bounded(transfers,2)
            for i,t in enumerate(transfers):
                if not isinstance(t,dict) or t.get("type")!="TRANSFER" or t.get("status")!="SUCCESS" or "event_id" not in t:
                    raise ValueError("Exact successful transfer claims required")
                if not all(isinstance(t.get(k),str) for k in ("sender","receiver","currency","event_id")):
                    raise ValueError("Incomplete transfer selector")
                if i and (normal(t["sender"])!=normal(transfers[i-1]["receiver"]) or t["currency"]!=transfers[0]["currency"]):
                    raise ValueError("Disconnected path scope")
                deps.append(visit(t,depth+1))
            ids=[t["event_id"] for t in transfers]
            sequence(ids)
            keys=[underlying(by_id[i]) for i in ids if i in by_id]
            if len(set(keys))!=len(keys):
                raise ValueError("Repeated underlying transaction")
        elif kind=="TEMPORAL_CORRELATION":
            fields(("type","event_ids","within_ms"),("clock_uncertainty_ms",))
            ids=c["event_ids"]
            if not isinstance(ids,list) or len(ids)!=2 or not all(isinstance(i,str) for i in ids) or ids[0]==ids[1]:
                raise ValueError("Two distinct event IDs required")
            ids=sorted(ids)
            c=dict(c,event_ids=ids)
            ms=c["within_ms"]
            if type(ms)!=int or not 0<=ms<=86400000:
                raise ValueError("Invalid correlation window")
            probe=dict(type="TIME_ORDER",first_event_id=ids[0],second_event_id=ids[1],clock_uncertainty_ms=skew)
            checked=verify(case,probe,events,legacy)
            status,reason=checked["status"],checked["reason"]
            records=proof_support(probe,checked,events)
            if reason in ("STRICTLY_AFTER","STRICTLY_BEFORE","TIME_INTERVALS_OVERLAP"):
                from verify.typed_claims import reference
                records=[dict(reference=reference(by_id[i]),roles=["claim_binding","interval_operand"]) for i in ids]
                if not legacy_operand_references:
                    for item,i in zip(records,ids,strict=True):
                        locator=by_id[i]["provenance"].get("locator")
                        if locator is not None:
                            item["reference"]["locator"]=locator
                (a,b),(x,y)=[bounds(by_id[i],skew) for i in ids]
                b-=timedelta(microseconds=1)
                y-=timedelta(microseconds=1)
                limit=timedelta(milliseconds=ms)
                if max(b-x,y-a)<=limit:
                    status,reason="VERIFIED","ALL_DISTANCES_WITHIN"
                elif max(x-b,a-y)>limit:
                    status,reason="REFUTED","ALL_DISTANCES_OUTSIDE"
                else:
                    status,reason="INSUFFICIENT","DISTANCE_UNCERTAIN"
        else:
            result=verify(case,c,events,legacy)
            status,reason=result["status"],result["reason"]
            records=proof_support(c,result,events) if status not in ("INVALID","UNSUPPORTED_TYPE") else []
        if deps:
            statuses={nodes[k]["status"] for k in deps}
            status=next(v for v in PRIORITY if v in statuses)
            reason="CONJUNCTION_"+status
        node=dict(claim=c,status=status,reason=reason,records=records,dependencies=deps)
        if kind in ("TRANSFER","CALL_BEFORE","TIME_ORDER"):
            node["decision"]=result
        key=digest(canonical(c))
        nodes[key]=node
        return key
    root=visit(claim,1)
    return dict(root=root,nodes=nodes)


def manifest(foundation,case,claim):
    snap=capture(foundation,case,bounded=True)
    return assemble(case,claim,snap["sources"],snap["legacy_count"])


def assemble(case,claim,sources,legacy,*,schema="prooftrail.graph.v3"):
    if type(legacy)!=int or legacy<0 or not isinstance(sources,list) or len(sources)>64:
        raise ValueError("Invalid graph inventory")
    if schema!="prooftrail.graph.v3" and any(s["recipe"]["parser"] in NEW_SOURCE_PARSERS for s in sources):
        raise ValueError("New source profiles require current graph identities")
    events=rebuild(case,sources,bounded=True)
    if schema not in {"prooftrail.graph.v1","prooftrail.graph.v2","prooftrail.graph.v3"}:
        raise ValueError("Unsupported graph schema")
    result=graph(case,claim,events,legacy,legacy_operand_references=schema!="prooftrail.graph.v3")
    bundle=dict(schema=schema,policy="graph-1",case_id=case,claim=result["nodes"][result["root"]]["claim"],
                sources=sources,legacy_count=legacy,snapshot_sha256=digest(canonical(events)),graph=result,
                identities=identities(),graph_code=digest(Path(__file__).read_bytes()))
    if schema=="prooftrail.graph.v1":
        bundle["graph_code"]="fb7500b73082ee530215d8c29e7f7eef3889b6bf3cce1732eb9821490d597bc7"
        bundle["identities"]["source_sha256"]=V3_PHASE6B_HASHES
    elif schema=="prooftrail.graph.v2":
        bundle["graph_code"]="22e9d700652c7ce188286d66dc4f960967ac1b8b5c5dbee7e09086202673a0ef"
        bundle["identities"]["source_sha256"]=V3_PHASE6C_HASHES
    if len(canonical(bundle))>GRAPH_BYTES-256:
        raise ValueError("Graph serialization budget exceeded")
    return bundle


def check_dependencies(stored):
    """Reject malformed or unreachable inventory before evidence reconstruction."""
    if not isinstance(stored,dict) or set(stored)!={"root","nodes"}:
        raise ValueError("Invalid graph inventory")
    nodes=stored["nodes"]
    if not isinstance(nodes,dict) or not 1<=len(nodes)<=64:
        raise ValueError("Graph node budget exceeded")
    edges=0
    for key,node in nodes.items():
        if not isinstance(node,dict) or digest(canonical(node["claim"]))!=key:
            raise ValueError("Child identity mismatch")
        refs=node["dependencies"]
        if (not isinstance(refs,list) or not all(isinstance(r,str) and r in nodes for r in refs)
                or len(set(refs))!=len(refs)):
            raise ValueError("Invalid graph dependency")
        edges+=len(refs)
    if edges>64:
        raise ValueError("Graph edge budget exceeded")
    seen=set()
    active=set()
    def walk(key):
        if key in active:
            raise ValueError("Graph dependency cycle")
        if key in seen:
            return
        if key not in nodes or len(active)>=4:
            raise ValueError("Graph root or dependency depth invalid")
        active.add(key)
        for child in nodes[key]["dependencies"]:
            walk(child)
        active.remove(key)
        seen.add(key)
    walk(stored["root"])
    if len(seen)!=len(nodes):
        raise ValueError("Disconnected graph node")


def replay(path,*,trusted_key=None,expected_digest=None):
    if trusted_key is None and expected_digest is None:
        raise ValueError("External trust required")
    with Path(path).open("rb") as f:
        raw=f.read(GRAPH_BYTES+1)
    if len(raw)>GRAPH_BYTES:
        raise ValueError("Oversized bundle")
    try:
        env=json.loads(raw,object_pairs_hook=unique_object)
        m=env["manifest"]
        payload=canonical(m)
        signature=bytes.fromhex(env["signature"])
        if set(env)!={"manifest","signature"} or len(signature)!=64 or expected_digest is not None and digest(payload)!=expected_digest:
            raise ValueError("Invalid graph envelope")
        if trusted_key is not None:
            Ed25519PublicKey.from_public_bytes(trusted_key).verify(signature,payload)
        if m.get("schema") not in ("prooftrail.graph.v1","prooftrail.graph.v2","prooftrail.graph.v3") or m.get("policy")!="graph-1":
            raise ValueError("Unsupported graph schema or policy")
        check_dependencies(m["graph"])
        rebuilt=assemble(m["case_id"],m["claim"],m["sources"],m["legacy_count"],schema=m["schema"])
        if (m["schema"]=="prooftrail.graph.v3" and
            m.get("graph_code")=="f61ccfa6df478a6d99c8534365cd1b12540c068a7b1ba6a8bc1b37d8af5c33df"):
            if any(s["recipe"]["parser"] in NEW_SOURCE_PARSERS for s in m["sources"]):
                raise ValueError("New source profiles require current graph identities")
            rebuilt["graph_code"]=m["graph_code"]
            rebuilt["identities"]["source_sha256"]=V3_PHASE6C_HASHES
        if canonical(rebuilt)!=payload:
            raise ValueError("Reconstructed graph differs")
        return rebuilt["graph"]
    except (KeyError,TypeError,AttributeError,InvalidSignature,RecursionError,OverflowError) as exc:
        raise ValueError("Invalid graph bundle") from exc


def replay_isolated(path,key,digest_value,*,timeout=15):
    script=Path(__file__).resolve().parents[1]/"replay_bundle.py"
    try:
        result=subprocess.run([sys.executable,str(script),str(Path(path).resolve()),"--graph",
                               "--trusted-key",key.hex(),"--expected-digest",digest_value],
                              capture_output=True,timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Graph replay deadline exceeded") from exc
    if result.returncode:
        raise ValueError("Isolated graph replay refused the bundle")
    return json.loads(result.stdout)
