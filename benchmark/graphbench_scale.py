"""GraphBench scale measurements using disposable cases and fresh worker processes."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from time import perf_counter
import tracemalloc
import uuid

import psutil
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from ai_assistant.gated import capture
from case_registry import create_case
from reports.bound_proof import export_bundle
from reports.compositional import assemble, graph
from vault.registration import Foundation


def trial(count,source_count,depth,root):
    f=Foundation(root/"meta",root/"vault",root/"ledger",root/"events")
    key=Ed25519PrivateKey.generate()
    case=create_case(f.db,"Synthetic scalability")
    sizes=[count//source_count+int(i<count%source_count) for i in range(source_count)]
    inputs=[]
    for j,n in enumerate(sizes):
        body="timestamp,user,ip,event_type,description\n"
        for i in range(n):
            body+=f"2026-01-01T08:00:00.{i*10:06d}Z,fiction,192.0.2.1,OBSERVED,{j}-{i}\n"
        inputs.append(body.encode())
    tracemalloc.start()
    t0=perf_counter()
    timings={}
    def phase(name,operation):
        start=perf_counter()
        result=operation()
        timings[name]=perf_counter()-start
        return result
    receipt=phase("registration",lambda:[
        f.register(case,f"source-{j}.csv",raw,"Engineering","",lambda:key,str(uuid.uuid4()))
        for j,raw in enumerate(inputs)])
    phase("parse_and_store",lambda:[f.ingest(case,i,"SYSLOG") for i in receipt])
    try:
        snap=phase("snapshot",lambda:capture(f,case,bounded=True))
        rows=sorted(snap["snapshot"],key=lambda e:e["event_time_utc"])
        claim=dict(type="EVENT_SEQUENCE",event_ids=[rows[0]["event_id"],rows[-1]["event_id"]])
        for _ in range(depth-2):
            claim=dict(type="COMPOSITE_CLAIM",children=[claim])
        phase("verification",lambda:graph(case,claim,snap["snapshot"]))
        bundle=phase("graph_assembly_with_reconstruction",lambda:assemble(case,claim,snap["sources"],0))
        path=root/"scale.ptbundle"
        phase("sign_serialize_write",lambda:export_bundle(path,bundle,key))
        script=Path("replay_bundle.py").resolve()
        phase("cold_standalone_replay",lambda:subprocess.run(
            [sys.executable,str(script),str(path),"--graph","--trusted-key",key.public_key().public_bytes_raw().hex()],
            cwd=root,timeout=15,check=True,capture_output=True))
        result={"status":"COMPLETE","proof_bytes":path.stat().st_size}
    except ValueError as exc:
        result={"status":"REFUSED","reason":str(exc)}
    timings["total"]=perf_counter()-t0
    _,peak=tracemalloc.get_traced_memory()
    tracemalloc.stop()
    rss=psutil.Process().memory_info()
    return dict(events=count,sources=source_count,depth=depth,seconds=timings,
                traced_peak_bytes=peak,worker_peak_working_set_bytes=getattr(rss,"peak_wset",None),
                worker_rss_at_end_bytes=rss.rss,**result)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--worker",type=int,nargs=3)
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    if args.worker:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            print(json.dumps(trial(*args.worker,Path(t))))
        return
    if args.output is None:
        p.error("--output is required")
    scenarios=[(n,1,2) for n in (25,100,250,500,1000,2000,2001)]+[(500,8,4)]
    results=[]
    for scenario in scenarios:
        for repeat in range(3):
            worker=subprocess.run([sys.executable,"-m","benchmark.graphbench_scale","--worker",
                                   *map(str,scenario)],capture_output=True,text=True,check=True,timeout=60)
            results.append(dict(repetition=repeat+1,**json.loads(worker.stdout)))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("x",encoding="utf8") as f:
        json.dump(dict(platform=platform.platform(),python=platform.python_version(),
                       processor=platform.processor(),logical_cpus=os.cpu_count(),runs=results),f,indent=2)


if __name__=="__main__":
    main()
