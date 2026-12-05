"""Matched synthetic local planner checks and bounded graph scaling."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from ai_assistant.gated import capture
from ai_assistant.graph_planner import execute_plan,plan
from ai_assistant.scoped import run_scope
from benchmark.graph_dev import fixture
from reports.bound_proof import canonical,export_bundle
from reports.compositional import assemble,replay_isolated


def compare(root):
    snap,ids,key=fixture(root)
    claim=dict(type="TIME_ORDER",first_event_id=ids[0],second_event_id=ids[1])
    scope=dict(case_id=snap["case_id"],operation="VERIFY",claim=claim)
    results=[]
    for n,q in enumerate(("Verify the approved first event precedes the second.",
                          "Receipt se pehle jo dispatch message tha, kya woh pehle aaya? Use approved records.")):
        for name in ("direct","iterative","plan_then_execute","deterministic"):
            t=perf_counter()
            if name in {"direct","deterministic"}:
                run=run_scope(snap,scope,"AI" if name=="direct" else "DETERMINISTIC",q)
                candidate=next((p["claim"] for p in run["proposals"] if p["claim"]==claim),None)
                trace=dict(rejected=len(run["rejected"]),error=run["model_error"])
            else:
                run=(plan if name=="iterative" else execute_plan)(snap,ids[:2],claim,q)
                candidate=run["candidate"]
                trace={k:run[k] for k in ("trace","status","raw_plan","error") if k in run}
            verdict=None
            if candidate is not None:
                m=assemble(snap["case_id"],candidate,snap["sources"],0)
                p=root/f"{n}-{name}.ptbundle"
                h=export_bundle(p,m,key)
                g=replay_isolated(p,key.public_key().public_bytes_raw(),h)
                verdict=g["nodes"][g["root"]]["status"]
            results.append(dict(question=n,mode=name,matched=candidate==claim,replay=verdict,
                                seconds=round(perf_counter()-t,3),trace=trace))
    print(json.dumps(results,indent=2))
    out=Path("benchmark_runs/phase6c1")
    out.mkdir(parents=True,exist_ok=True)
    (out/"planner.json").write_text(json.dumps(results,indent=2))


def scale(root):
    import base64
    import uuid
    from reports.bound_proof import digest
    snap,ids,key=fixture(root)
    for size in (50,250,1000,1997,1998):
        data=b"timestamp,caller,receiver,duration_seconds\n"+b"2026-01-01T08:00:00Z,a,b,2\n"*size
        m=dict(action="EVIDENCE_REGISTERED",case_id=snap["case_id"],size_bytes=len(data),
               sha256=digest(data),filename="scale.csv",evidence_id="EV-"+uuid.uuid4().hex.upper())
        sources=snap["sources"]+[dict(registration=m,bytes_base64=base64.b64encode(data).decode(),
                                    recipe=dict(parser="csv-v1",timezone=None,source_type="CDR"))]
        tracemalloc.start()
        start=perf_counter()
        try:
            proof=assemble(snap["case_id"],dict(type="EVENT_SEQUENCE",event_ids=ids),sources,0)
            result=dict(proof_bytes=len(canonical(proof)))
        except ValueError as exc:
            result=dict(refusal=str(exc))
        _,peak=tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(json.dumps(dict(events=size+3,seconds=round(perf_counter()-start,3),peak_python_bytes=peak,**result)))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--scale",action="store_true")
    args=parser.parse_args()
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        (scale if args.scale else compare)(Path(folder))
