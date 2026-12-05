"""Read a source-bound snapshot on stdin and return ranked record locators."""
import json
from pathlib import Path
import sys
from ai_assistant.gated import snapshot_id
from ai_assistant.scoped import prepare
from ai_assistant.semantic_index import Encoder,Index
from benchmark.phase5.v2 import rank
from verify.typed_claims import details,reference,underlying,observation


def main():
    request=json.load(sys.stdin)
    snap=request["snapshot"]
    case=snap["case_id"]
    events=prepare(snap,dict(case_id=case,operation="LEADS",claim=None))
    groups={}
    for e in sorted(events,key=lambda e:e["event_id"]):
        groups.setdefault((underlying(e),observation(e)),[]).append(e)
    rows=[]
    for group in groups.values():
        e=group[0]
        rows.append(dict(case_id=case,event_id=e["event_id"],ref=e["event_id"],source=e["source_type"],
                         time=e["event_time_utc"],actor=e["actor"] or "",target=e["target"] or "",
                         text=e["message"] or "",transaction_id=details(e).get("transaction_id",""),
                         status=details(e).get("status",""),references=[reference(v) for v in group]))
    if not rows:
        print("[]")
        return
    identity=snapshot_id(snap)
    encoder=Encoder(Path(request.get("encoder_path", Path(__file__).resolve().parents[1]/"benchmark_runs/encoder-e5-small")))
    index=Index(case,identity,rows,encoder)
    ranked=index.query(case,identity,request["question"],4,rank(case,rows,request["question"],True,12))
    print(json.dumps([dict(snapshot=identity,references=r["references"]) for r in ranked]))


if __name__=="__main__":main()
