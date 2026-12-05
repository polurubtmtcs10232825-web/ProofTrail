"""Preliminary author-reviewed evaluation, isolated from the independent protocol."""
import argparse
import hashlib
import json
from pathlib import Path

from ai_assistant import model_config, scoped
from ai_assistant.gated import MAX_CONTEXT, SYSTEM, capture
from ai_assistant.local_model import generate
from benchmark.answer_sets import OPERATIONS, proposition, set_score
from benchmark.author_packet import foundation, prepare_packet
from benchmark.evaluate import model_metadata, write_json
from benchmark.review_run import export_metrics, paired_run
from reports.bound_proof import canonical, replay_bundle, unique_object
from vault.signing_identity import load_or_create_signing_key

ROOT = Path("benchmark_runs/author-review-v1")
LABEL = "Preliminary author-reviewed evaluation without independent validation"
MODES = ("AI","DETERMINISTIC","COMBINED")
VERDICTS = {"VERIFIED","REFUTED","INSUFFICIENT","CONFLICTING","AMBIGUOUS"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def digest_file(path):
    return digest(path.read_bytes())


def signing_key(root):
    path=root/"synthetic.pem"
    if not path.is_file():
        raise ValueError("Missing author-review signing identity")
    return load_or_create_signing_key(path,"author-review-v1 synthetic")


def scope_for(row):
    return dict(case_id=row["case_id"],operation=OPERATIONS[row["category"]],claim=row["scope"])


def review(root):
    dataset=read(root/"dataset.json")
    rows=read(root/"author-worksheet.json")
    if len(rows)!=len(dataset["questions"]):
        raise ValueError("Review every worksheet entry")
    snaps={}
    events={}
    for case,case_id in dataset["cases"].items():
        folder=root/"evidence"/case
        snap=capture(foundation(root/"workspace"/case),case_id)
        if read(folder/"observations.json")!=snap["snapshot"]:
            raise ValueError("Observed snapshot changed")
        hashes={p.relative_to(root).as_posix():digest_file(p) for p in folder.glob("*.csv")}
        if hashes!={p:v for p,v in dataset["evidence_sha256"].items() if p.startswith(f"evidence/{case}/")} or set(hashes.values())!={s["registration"]["sha256"] for s in snap["sources"]}:
            raise ValueError("Original evidence changed")
        snaps[case]=snap
        events[case]={e["event_id"]:e for e in snap["snapshot"]}
    authors=set()
    for row,question in zip(rows,dataset["questions"],strict=True):
        if any(row.get(k)!=v for k,v in question.items()):
            raise ValueError("Question, case, or proposed scope changed")
        author=row.get("author","").strip()
        if not author or row.get("confirmed") is not True or not row.get("rationale","").strip():
            raise ValueError(f"{row['id']}: author, rationale and manual confirmation required")
        authors.add(author)
        assistance=row.get("ai_assistance")
        if assistance not in ("NONE","AI_ASSISTED") or (assistance=="AI_ASSISTED" and not row.get("ai_notes","").strip()):
            raise ValueError(f"{row['id']}: record AI assistance")
        verdict=row["expected_verdict"]
        answers=row["expected_claims"]
        refs=row["evidence_references"]
        by_id=events[row["case"]]
        if verdict not in VERDICTS or not isinstance(answers,list) or bool(answers)!=(verdict=="VERIFIED"):
            raise ValueError(f"{row['id']}: invalid verdict or expected claims")
        if row["category"]!="MULTI" and len(answers)>1:
            raise ValueError("Expected at most one verified claim")
        if not isinstance(refs,list) or not all(isinstance(r,str) for r in refs) or not set(refs)<=by_id.keys():
            raise ValueError("Evidence references must be from the original case")
        if verdict!="INSUFFICIENT" and not refs:
            raise ValueError("Citations required for this verdict")
        scoped.prepare(snaps[row["case"]],scope_for(row))
        keys=set()
        for answer in answers:
            if not isinstance(answer,dict) or set(answer)!={"claim","record_ids"}:
                raise ValueError("Expected claim object with record_ids")
            cited=answer["record_ids"]
            if not isinstance(cited,list) or not cited or not set(cited)<=set(refs):
                raise ValueError("Expected claim must cite supporting records from this row")
            scoped.prepare(snaps[row["case"]],dict(case_id=row["case_id"],operation="VERIFY",claim=answer["claim"]))
            key=proposition(answer["claim"],by_id)
            if key in keys:
                raise ValueError("Duplicate expected proposition")
            keys.add(key)
    if len(authors)!=1:
        raise ValueError("One consistent author identity required")
    return rows,snaps,events


def model_identity():
    if model_config.OLLAMA_MODEL!="gemma3:4b" or model_config.OLLAMA_URL not in {
        "http://localhost:11434/api/generate","http://127.0.0.1:11434/api/generate"
    }:
        raise ValueError("Use the existing local gemma3:4b endpoint for this protocol")
    metadata=model_metadata(11434)
    if not metadata["model"].get("digest"):
        raise ValueError("Missing local model digest")
    return dict(endpoint=model_config.OLLAMA_URL,**metadata)


def manifest(root, rows, snaps, public):
    files=[Path(p) for p in ("case_registry.py","event_store.py","replay_bundle.py",
                              "requirements-win-py315.lock","docs/AUTHOR_REVIEW_EVALUATION.md")]
    for directory in ("ai_assistant","benchmark","ingestors","verify","reports","vault","graphs"):
        files.extend(Path(directory).rglob("*.py"))
    prompts={}
    for row in rows:
        def fingerprint(url,payload):
            prompts[row["id"]]=digest(canonical(payload))
            return '{"proposals":[]}'
        scoped.run_scope(snaps[row["case"]],scope_for(row),"AI",row["question"],transport=fingerprint)
        if row["id"] not in prompts:
            raise ValueError("Could not freeze scope prompt")
    inputs=[root/"dataset.json",root/"author-worksheet.json",*root.glob("evidence/*/*")]
    return dict(protocol="author-review-v1",evaluation=LABEL,model=model_identity(),public_key=public.hex(),
                modes=list(MODES),inputs={p.relative_to(root).as_posix():digest_file(p) for p in inputs},
                code={p.as_posix():digest_file(p) for p in sorted(files)},
                captures={case:digest(canonical(snap)) for case,snap in snaps.items()},
                prompts=prompts,system_sha256=digest(SYSTEM.encode()),
                retrieval=dict(rule=scoped.RULE,max_context=MAX_CONTEXT,max_candidates=scoped.MAX_CANDIDATES,
                               implementation="ai_assistant/gated.py"))


def metrics_for(row, snap, events, out, data, public):
    for mode,run in data["modes"].items():
        findings=[]
        cited=correct=0
        for n,item in enumerate(run["proposals"]):
            decision=item["decision"]
            if decision["status"]!="VERIFIED":
                continue
            claim=item["claim"]
            expected_digest=digest(canonical(dict(snap,claim=claim,decision=decision)))
            verified=replay_bundle(out/f'{row["id"]}-{mode}-{n}.ptbundle',trusted_key=public,
                                   expected_digest=expected_digest)
            refs={e["event_id"] for e in verified["supporting_events"]}
            findings.append(dict(claim=claim,record_ids=sorted(refs)))
            if "ai" in item["origins"]:
                proposed={e["event_id"] for e in item["evidence_references"]["ai"]}
                cited+=len(proposed)
                correct+=len(proposed & refs)
        score=set_score(row["expected_claims"],findings,events)
        rejected=run["rejected"]
        stages=run["stages_seconds"]
        yield dict(evaluation=LABEL,id=row["id"],category=row["category"],mode=mode,**score,
                   gold_findings=len(row["expected_claims"]),replayed=len(findings),
                   correct_abstention=int(not row["expected_claims"] and not findings),
                   incorrect_abstention=int(bool(row["expected_claims"]) and not findings),
                   ai_citation_correct=correct,ai_citations=cited,citation_accuracy=correct/cited if cited else None,
                   out_of_scope=sum(r["reason"]=="Proposal changes approved scope" for r in rejected),
                   rejected=len(rejected),unsupported_submissions=sum(i["decision"]["status"]!="VERIFIED" for i in run["proposals"])
                   if scope_for(row)["operation"]=="DISCOVER" else None,
                   explicit_correct=int(any(i["decision"]["status"]==row["expected_verdict"] for i in run["proposals"]))
                   if scope_for(row)["operation"]=="VERIFY" else None,
                   model_error=run["model_error"],truncated=run["limited"],
                   elapsed_seconds=run["elapsed_seconds"],**{k+"_seconds":v for k,v in stages.items()})


def mode_summary(metrics):
    summary=[]
    for mode in MODES:
        rows=[r for r in metrics if r["mode"]==mode]
        tp,fp,fn,gold,cited,correct=(sum(r[k] for r in rows) for k in
            ("tp","fp","fn","gold_findings","ai_citations","ai_citation_correct"))
        checks=[r["explicit_correct"] for r in rows if r["explicit_correct"] is not None]
        summary.append(dict(
            evaluation=LABEL,mode=mode,questions=len(rows),tp=tp,fp=fp,fn=fn,
            precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None,
            f1=2*tp/(2*tp+fp+fn) if tp+fp+fn else None,
            exact_set_accuracy=sum(r["exact_set"] for r in rows)/len(rows),
            verified_finding_coverage=tp/gold if gold else None,
            citation_accuracy=correct/cited if cited else None,ai_citations=cited,
            explicit_accuracy=sum(checks)/len(checks) if checks else None,explicit_checks=len(checks),
            model_errors=sum(bool(r["model_error"]) for r in rows),
            **{k:sum(r[k] or 0 for r in rows) for k in (
                "correct_abstention","incorrect_abstention","replayed","rejected","out_of_scope",
                "unsupported_submissions","elapsed_seconds")}))
    return summary


def execute(action, root, expected=None, authorized=False):
    if action=="prepare":
        root.mkdir(parents=True,exist_ok=False)
        key=load_or_create_signing_key(root/"synthetic.pem","author-review-v1 synthetic")
        prepare_packet(root,key)
        return
    if action in ("evaluate","metrics") and (not authorized or not expected):
        raise ValueError("Explicit author-evaluation authorization and trusted freeze required")
    rows,snaps,events=review(root)
    if action=="validate":
        print(f"{LABEL}: {len(rows)} confirmed questions")
        return
    key=signing_key(root)
    public=key.public_key().public_bytes_raw()
    frozen=root/"freeze.json"
    current=manifest(root,rows,snaps,public)
    if action=="freeze":
        with frozen.open("xb") as f:
            f.write(canonical(current))
        print(digest_file(frozen))
        return
    if expected!=digest_file(frozen) or current!=read(frozen):
        raise ValueError("Author-review freeze mismatch")
    out=root/f"results-{expected}"
    out.mkdir(exist_ok=True)
    write_json(out/"evaluation.json",dict(label=LABEL,freeze=expected))
    metrics=[]
    for row in rows:
        stem=row["id"]
        scope=scope_for(row)
        snap=snaps[row["case"]]
        path=out/f"{stem}.json"
        def frozen_generate(url,payload):
            if digest(canonical(payload))!=current["prompts"][stem] or url!=current["model"]["endpoint"] or model_identity()!=current["model"]:
                raise RuntimeError("Frozen prompt or model identity changed")
            response=generate(url,payload)
            if model_identity()!=current["model"]:
                raise RuntimeError("Model identity changed during inference")
            return response
        if action=="evaluate" and not path.exists():
            paired_run(out,stem,snap,scope,row["question"],key,frozen_generate)
        envelope=read(path)
        data=envelope["data"]
        key.public_key().verify(bytes.fromhex(envelope["signature"]),canonical(data))
        if (data["id"]!=stem or data["scope"]!=scope or data["question"]!=row["question"] or data["freeze"]!=expected
                or tuple(data["modes"])!=MODES or digest(canonical(data["exchange"]["payload"]))!=current["prompts"][stem]):
            raise ValueError("Saved result does not match the author-review freeze")
        metrics.extend(metrics_for(row,snap,events[row["case"]],out,data,public))
    export_metrics(out,metrics)
    write_json(out/"by-mode.json",mode_summary(metrics))
    summary=read(out/"summary.json")
    write_json(out/"summary.json",[dict(evaluation=LABEL,**r) for r in summary])
    chart=out/"exact-set.svg"
    chart.write_text(chart.read_text().replace("Replay-backed exact set accuracy",LABEL+": exact-set accuracy"),encoding="utf8")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("prepare","validate","freeze","evaluate","metrics"))
    parser.add_argument("--trusted-freeze")
    parser.add_argument("--authorized-author-inference",action="store_true")
    args=parser.parse_args()
    try:
        execute(args.action,ROOT,args.trusted_freeze,args.authorized_author_inference)
    except (OSError, ValueError) as exc:
        parser.exit(1,f"Author review: {exc}\n")


if __name__=="__main__":
    main()
