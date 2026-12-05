"""Development-only paired responses across all supported claim types."""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

from ai_assistant.gated import capture,snapshot_id
from ai_assistant.interpretation import interpret
from ai_assistant.local_model import generate
from ai_assistant.scoped import run_scope
from benchmark.answer_key import specification
from benchmark.dataset import cases
from benchmark.evaluate import case_snapshot,write_json
from reports.bound_proof import export_bundle,replay_bundle
from vault.signing_identity import load_or_create_signing_key


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--offline",action="store_true")
    args=p.parse_args()
    root=Path("benchmark_runs")/("release-offline" if args.offline else "release-development")
    root.mkdir(parents=True,exist_ok=True)
    key=load_or_create_signing_key(root/"synthetic.pem","synthetic-release-demo")
    for case in cases("development"):
        if case["scenario"] not in ("payments","arrest","conflict"):continue
        snap,specs,_=case_snapshot(root/case["code"],case,key)
        for spec in specs:
            if case["scenario"]=="arrest" and spec["id"] not in ("order","call_before"):continue
            if case["scenario"]=="conflict" and spec["id"]!="target":continue
            if case["scenario"]=="payments" and spec["id"]=="order":continue
            path=root/(case["code"]+"-"+spec["id"]+".json")
            if path.exists():continue
            claim=spec["claim"]
            intent="VERIFY" if spec["verdict"] in ("CONFLICTING","AMBIGUOUS","REFUTED") else "DISCOVER"
            scope=dict(case_id=snap["case_id"],operation=intent,claim=claim)
            q=("Find the directed call before payment" if claim["type"]=="CALL_BEFORE" else
               "CDR aur system log ka time order check karo" if claim["type"]=="TIME_ORDER" else
               f"{claim['sender']} se {claim['receiver']} ko {claim['amount_minor']} paise INR SUCCESS "
               f"{claim.get('transaction_id','')} "+("verify" if intent=="VERIFY" else "dikhao"))
            saved={}
            def transport(url,payload):
                if args.offline:raise OSError("deliberately offline")
                if not saved:
                    saved["input"]=payload
                    try:saved["raw"]=generate(url,payload,timeout=45)
                    except OSError as exc:saved["error"]=str(exc)
                if saved["input"]!=payload:raise ValueError("Paired prompts differ")
                if "error" in saved:raise OSError(saved["error"])
                return saved["raw"]
            result=dict(expected=spec,scope=scope,question=q,snapshot=snapshot_id(snap),modes={})
            for method in ("keyword","gemma"):
                try:
                    if method=="gemma" and args.offline:continue
                    candidate=interpret(snap,q,method)
                    result[method]=dict(candidate=candidate,exact=candidate["scope"]==scope)
                except (ValueError,OSError) as exc:result[method]=dict(error=str(exc),exact=False)
            for mode in ("AI","DETERMINISTIC","COMBINED"):
                start=perf_counter()
                run=run_scope(snap,scope,mode,q,transport=transport)
                prop_time=perf_counter()-start
                proofs=[]
                for n,item in enumerate(run["proposals"]):
                    if item["decision"]["status"]!="VERIFIED":continue
                    bundle=root/f"{path.stem}-{mode}-{n}.ptbundle"
                    export_bundle(bundle,dict(snap,claim=item["claim"],decision=item["decision"]),key)
                    proofs.append(replay_bundle(bundle,trusted_key=key.public_key().public_bytes_raw())["status"])
                result["modes"][mode]=dict(run=run,proposal_seconds=prop_time,
                    investigation_and_replay_seconds=perf_counter()-start,proofs=proofs)
            result["model_exchange"]=saved
            write_json(path,result)
    for mode in ("AI","DETERMINISTIC","COMBINED"):
        rows=[json.loads(p.read_text()) for p in root.glob("*.json")]
        for intent in ("VERIFY","DISCOVER"):
            subset=[r for r in rows if r["scope"]["operation"]==intent]
            print(mode,intent,[(r["expected"]["verdict"],[p["decision"]["status"] for p in r["modes"][mode]["run"]["proposals"]],
                len(r["modes"][mode]["run"]["rejected"]),len(r["modes"][mode]["proofs"])) for r in subset])
    print("interpretation",[(m,sum(r.get(m,{}).get("exact",False) for r in rows),len(rows)) for m in ("keyword","gemma")])


if __name__=="__main__":
    main()
