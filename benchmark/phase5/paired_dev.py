"""Paired proposals on an ingested development case. Frozen source locators bind aliases."""
import json
from collections import defaultdict
from time import perf_counter
import uuid

from ai_assistant.compact import gated_selections
from ai_assistant.gated import SYSTEM, capture, proposal_result, schema
from ai_assistant.local_model import generate
from benchmark.dataset import csv_bytes
from benchmark.evaluate import model_metadata, parse_proposals, write_json
from benchmark.phase5.v2 import ROOT, dump, rank, scenario
from case_registry import create_case, list_cases
from vault.registration import Foundation
from vault.signing_identity import load_or_create_signing_key


def main():
    folder=ROOT/"paired-validation-0"
    folder.mkdir(parents=True,exist_ok=True)
    f=Foundation(folder/"evidence.sqlite",folder/"vault",folder/"ledger.sqlite",folder/"events.sqlite")
    case=next(iter(list_cases(f.db)),None) or create_case(f.db,"v2 validation 0")
    key=load_or_create_signing_key(folder/"synthetic.pem","disposable-synthetic-benchmark")
    synthetic,rows,files,tasks=scenario("validation",0)
    for source,data in files.items():
        eid=f.register(case,source+".csv",csv_bytes(source,data),"Synthetic research","",lambda:key,
                       str(uuid.UUID(bytes=__import__("hashlib").sha256((case+source).encode()).digest()[:16],version=4)))
        f.ingest(case,eid,source)
    snap=capture(f,case)
    by_locator={(e["source_type"],e["source_row"]):e for e in snap["snapshot"]}
    pos=defaultdict(lambda:1)
    actual={}
    for r in rows:
        pos[r["source"]]+=1
        actual[r["ref"]]=by_locator[r["source"],pos[r["source"]]]
    model=model_metadata(11434)["model"]["digest"]
    for j,(q,_,expected) in enumerate(tasks):
        ctx=rank(synthetic,rows,q,True,4)
        ctx=[dict(r,case_id=case,event_id=actual[r["ref"]]["event_id"]) for r in ctx]
        packet=[dict(r,event_type=actual[r["ref"]]["event_type"]) for r in ctx]
        b=json.loads((ROOT/"selector-v1"/f"{model}-0-{j}.json").read_text())
        bdec=gated_selections(snap,b["raw"],ctx) if b["selected"] is not None else []
        path=folder/f"question-{j}.json"
        if path.exists():
            continue
        payload=dict(model="gemma3:4b",system=SYSTEM,prompt=dump(dict(question=q,evidence=packet)),
                     stream=False,format=schema([r["event_id"] for r in ctx]),
                     options=dict(temperature=0,seed=42,num_ctx=2048,num_predict=750))
        start=perf_counter()
        raw=generate("http://localhost:11434/api/generate",payload)
        elapsed=perf_counter()-start
        try:
            proposals=parse_proposals(raw)
            adec=[proposal_result(snap,p,packet) for p in proposals]
        except ValueError:
            adec=None
        write_json(path,dict(model=model,expected=expected,raw=raw,baseline=adec,seconds=elapsed,
                             compact=bdec,aliases={r["event_id"]:r["ref"] for r in ctx}))


if __name__=="__main__":
    main()
