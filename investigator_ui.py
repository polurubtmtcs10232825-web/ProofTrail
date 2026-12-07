"""Streamlit question-first workspace, composed with the existing custody and PDF services."""
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

import streamlit as st

from ai_assistant.gated import capture, snapshot_id
from ai_assistant.investigator import (PATTERN_LABELS, build_proof, describe, followup_entry, fresh,
                                       investigate, inventory_id)
from reports.bound_proof import canonical, digest, export_bundle
from reports.compositional import replay_isolated
from reports.investigation_report import render
from ai_assistant.comparison import compare, select
from ai_assistant.providers import MLXProvider
from ai_assistant.investigator import ExaminationLimits


def semantic_records(snapshot,question):
    root=Path(__file__).resolve().parent
    runtime = Path(os.environ.get("PROOFTRAIL_SEMANTIC_PYTHON", sys.executable)).expanduser()
    model = Path(os.environ.get("PROOFTRAIL_SEMANTIC_MODEL_DIR", root/"benchmark_runs/encoder-e5-small")).expanduser()
    if not runtime.is_absolute() or not runtime.is_file() or not model.is_dir():
        raise ValueError("Optional semantic Python or local encoder unavailable")
    proc=subprocess.run([str(runtime),"-m","benchmark.semantic_query"],cwd=root,text=True,capture_output=True,
                        input=json.dumps(dict(snapshot=snapshot,question=question,encoder_path=str(model.resolve()))),timeout=20)
    if proc.returncode:
        raise ValueError("Local multilingual encoder or runtime unavailable")
    rows=json.loads(proc.stdout)
    return [row for row in rows if row["snapshot"] == snapshot_id(snapshot)]


def optional_semantic(snapshot, question):
    return [ref["event_id"] for row in semantic_records(snapshot, question) for ref in row["references"]]


def report_bytes(foundation,case,result,inventory,receipts,pdf_renderer,pdf):
    fresh(foundation,case,result)
    verified=[]
    for receipt in receipts:
        try:
            g=replay_isolated(receipt["path"],bytes.fromhex(receipt["key"]),receipt["digest"])
            node=g["nodes"][g["root"]]
            if node["status"]=="VERIFIED" and node["claim"]==receipt["claim"]:
                verified.append(receipt)
        except (ValueError,OSError,KeyError):
            continue
    text=render(case,result,inventory,verified)
    return pdf_renderer(text) if pdf else text.encode()


def workspace(foundation, case, reports, signing_key, custody_value, pdf_renderer):
    st.header("AI forensic investigator")
    st.caption("Register sources in Event timeline, then ask a question about this case.")
    key=f"investigator-{case}"
    previous=st.session_state.get(key)
    objective=st.text_area("What would you like to investigate?",max_chars=1600,key=key+"-question",
                           placeholder="How do the recorded communications, payments and system activity relate?")
    authorized=st.checkbox("Authorize analysis of this case for the question above",
                           key=key+"-authorize-"+digest(objective.encode()))
    semantic=st.checkbox("Use optional local multilingual search",key=key+"-semantic")
    mode=st.radio("Analysis model", ["Gemma 3 4B", "ProofTrail-FM (experimental)", "Compare both"],
                  key=key+"-model", horizontal=True)
    depth=st.radio("Investigation mode", ["Quick", "Deep"], key=key+"-depth", horizontal=True,
                   help="Quick uses one bounded model call; Deep enables multi-packet analysis and VDEA-style follow-up.")
    if st.button("Investigate evidence",disabled=not objective.strip() or not authorized,key=key+"-run"):
        try:
            with st.spinner("Planning the search, examining records and checking candidate claims"):
                inventory_stamp=inventory_id(foundation,case)
                snap=capture(foundation,case,bounded=True)
                matching = (previous and previous["snapshot"] == snapshot_id(snap)
                            and previous.get("inventory") == inventory_stamp)
                history = [*previous.get("history_context", []),
                           followup_entry(previous, st.session_state.get(key+"-receipts", []))] if matching else []
                mlx = None
                if mode in {"ProofTrail-FM (experimental)", "Compare both"}:
                    provider_key = "prooftrail-mlx-provider-" + os.environ.get("PROOFTRAIL_MLX_MODEL", "Qwen/Qwen3-1.7B")
                    mlx = st.session_state.get(provider_key)
                    if mlx is None:
                        mlx = MLXProvider(os.environ.get("PROOFTRAIL_MLX_MODEL", "Qwen/Qwen3-1.7B"),
                            adapter=os.environ.get("PROOFTRAIL_MLX_ADAPTER") or None,
                            executable=os.environ.get("PROOFTRAIL_MLX_PYTHON", str(Path(__file__).resolve().parent/".mlx-venv/bin/python")))
                        st.session_state[provider_key] = mlx
                runs=[]
                limits = (ExaminationLimits(packets=1, per_packet=8, records=18, calls=1,
                                            context=6000, generation=650, seconds=45,
                                            planning=False, repair=False)
                          if depth == "Quick" else ExaminationLimits())
                if mode in {"Gemma 3 4B", "Compare both"}:
                    gemma=investigate(snap,objective,history=history,
                                      semantic=optional_semantic if semantic else None, limits=limits)
                    gemma["model"]="Gemma 3 4B"; runs.append(gemma)
                if mode in {"ProofTrail-FM (experimental)", "Compare both"}:
                    smaller=investigate(snap,objective,history=history,provider=mlx,
                                        semantic=optional_semantic if semantic else None, limits=limits)
                    smaller["model"]="ProofTrail-FM (experimental)"; runs.append(smaller)
                st.session_state[key]=runs[0]
                st.session_state[key]["inventory"]=inventory_stamp
                if len(runs)>1:
                    st.session_state[key+"-comparison"]=compare(objective,snap,[
                        {"model":r["model"],"claims":r["candidates"],"summary":r["summary"],
                         "failures":r["failures"],"latency_seconds":r["seconds"]} for r in runs])
                    st.session_state[key+"-model-results"]=runs
                else:
                    st.session_state.pop(key+"-comparison",None)
                    st.session_state.pop(key+"-model-results",None)
                st.session_state[key+"-receipts"]=[]
        except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as exc:
            st.error(f"Investigation unavailable: {exc}")
    result=st.session_state.get(key)
    if not result:
        return
    comparison_result=st.session_state.get(key+"-comparison")
    if comparison_result:
        st.subheader("Independent model comparison")
        st.caption("Both models received the same immutable snapshot and objective; model outputs are not shared.")
        for model_result in st.session_state.get(key+"-model-results", []):
            with st.expander(f"{model_result.get('model')} · {model_result.get('seconds', 0):.2f}s", expanded=True):
                st.write(model_result.get("overview", "No accepted summary"))
                st.write("Failures:", model_result.get("failures", []))
                st.json(model_result.get("candidates", []))
        st.json(comparison_result["agreement"])
    if objective.strip()!=result["question"]:
        st.info("Run the current question to replace the previous result.")
        return
    try:
        snap=fresh(foundation,case,result)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        st.warning(str(exc))
        return
    if result["failures"]:
        for item in result["failures"]:
            st.warning(item)
    st.subheader("Analysis and coverage")
    coverage = result["coverage"]
    st.caption(f"Elapsed {result.get('seconds', 0):.2f}s · model calls {coverage.get('calls', 0)} · model time {result.get('timings', {}).get('model_seconds', 0):.2f}s")
    columns = st.columns(4)
    columns[0].metric("Case records", coverage["total"])
    columns[1].metric("Searched", coverage["searched"])
    columns[2].metric("Selected", coverage["retrieved"])
    columns[3].metric("Sent to local model", coverage["submitted_to_synthesis"])
    st.caption(f"{coverage['omitted_from_model']} case records were outside model input. "
               f"{coverage['examined_model']} appeared in packets with an accepted response. "
               "These counts measure coverage, not factual understanding.")
    st.dataframe([
        {"Evidence profile": source, "Available": count,
         "Selected": coverage["retrieved_sources"].get(source, 0),
         "Accepted packet": coverage["examined_sources"].get(source, 0)}
        for source, count in sorted(coverage["sources"].items())
    ], hide_index=True)
    if coverage["flagged_fields"]:
        st.warning("Instruction-like text was held out of model excerpts. The original records are available for inspection.")
    if coverage["truncated_fields"]:
        st.caption(f"Model excerpts were shortened in {len(coverage['truncated_fields'])} records.")
    if result["history_context"]:
        st.caption("This answer used prior objectives, cited records, findings and unresolved questions from the current evidence snapshot.")
    with st.expander("Advanced coverage and model trace"):
        st.json(coverage)
        st.json(result["trace"])
    operations=foundation.operations(case)
    inventory=[dict(json.loads(row["manifest"]),ingestion=row["ingestion"] or "not ingested") for row in operations]
    unparsed=[i for i in inventory if i["ingestion"]!="COMPLETE"]
    st.write(f"Registered acquisitions outside parsed analysis: {len(unparsed)}")
    if unparsed:
        st.dataframe([{"file":i["filename"],"ingestion":i["ingestion"]} for i in unparsed])
    if result["plan"]:
        with st.expander("Gemma search plan"):
            st.json(result["plan"])
    st.subheader("Executive summary")
    st.caption("Gemma · examiner review required" if result["synthesis_ok"] else "Deterministic coverage summary")
    for item in result["summary"]:
        st.text(item["text"]+" ["+", ".join(item["refs"])+"]")
    if not result["summary"]:
        st.info("No records were selected for this question.")
    st.subheader("Relevant records in recorded time order")
    views=sorted(result["aliases"].items(),key=lambda item:(item[1]["utc"],item[0]))
    if views:
        profile = st.selectbox("Timeline source filter", ["All sources", *sorted(coverage["retrieved_sources"])],
                               key=key+"-source")
        timeline = [(a,r) for a,r in views if profile == "All sources" or r["source"] == profile]
        st.dataframe([dict(alias=a,source=r["source"],utc=r["utc"],precision=r["precision"],
                           activity=r["event_type"],actor=r["actor"],target=r["target"],
                           amount_minor=r["amount_minor"],currency=r["currency"],text=r["text"][:250]) for a,r in timeline], hide_index=True)
        st.subheader("Source records and observed identifiers")
        st.dataframe([dict(reference=a, source=r["source"], recorded_actor=r["actor"],
                           recorded_target=r["target"], event=r["event_type"]) for a,r in timeline], hide_index=True)
        with st.expander("Inspect a source record"):
            alias=st.selectbox("Evidence reference",list(result["aliases"]),key=key+"-reference")
            record=result["aliases"][alias]
            st.text(f"{record['file']} · {record['source']} · {record['utc']}")
            st.text(f"{record['actor'] or '—'} → {record['target'] or '—'}")
            if record["text"]:
                st.text(record["text"])
            with st.expander("Technical source locator and recorded fields"):
                st.json(record)
            def original():
                fresh(foundation,case,result)
                op=foundation.operation(case,record["acquisition"])
                manifest=json.loads(op["manifest"])
                foundation._custody(manifest,op["block_id"])
                return custody_value("EXAMINE",[record["acquisition"]],
                                     lambda:foundation._verified_bytes(manifest)[0],
                                     "original evidence prepared for inspection",lambda b:b)
            st.download_button("Download original evidence",data=original,
                               file_name=record["acquisition"]+".bin",mime="application/octet-stream",key=key+"-original")
    for section,label in (("observations","LLM observation summaries"),
                          ("interpretations","LLM interpretations"),("leads","LLM investigative leads")):
        if result["analysis"][section]:
            st.subheader(label)
            for row in result["analysis"][section]:
                st.text(row["text"]+" ["+", ".join(row["refs"])+"]")
    if result["conflicts"]:
        st.subheader("Contradictory source observations")
        for conflict in result["conflicts"]:
            st.text(conflict["note"]+" ["+", ".join(conflict["refs"])+"]")
            if conflict["omitted_peers"]:
                st.caption(f"{conflict['omitted_peers']} competing source records were outside the selection.")
    if result["deterministic_leads"]:
        st.subheader("Deterministic leads for review")
        for lead in result["deterministic_leads"]:
            st.text(PATTERN_LABELS.get(lead["kind"], lead["kind"])+" ["+", ".join(lead["refs"])+"]")
        with st.expander("Technical pattern identifiers"):
            st.json(result["deterministic_leads"])
    if result["questions"] or result["limitations"]:
        st.subheader("Uncertainties and follow-up")
        for text in result["limitations"]+result["questions"]:
            st.text(text)
    if result["rejected"]:
        with st.expander("Rejected model entries"):
            for text in result["rejected"]:
                st.text(text)
    candidates=result["candidates"]
    receipts=st.session_state.get(key+"-receipts",[])
    if candidates:
        st.subheader("Automatically checked candidate claims")
        for i,item in enumerate(candidates):
            with st.expander(f"{i+1}. {item['claim']['type']} — {item['verdict']}"):
                st.text(describe(item["claim"],result["aliases"]))
                st.caption(item["reason"])
                with st.expander("Typed claim and decision graph"):
                    st.json(item)
        chosen=st.multiselect("Exact candidates to approve for proof export",
                              [i for i,c in enumerate(candidates) if c["verdict"]=="VERIFIED"],
                              format_func=lambda i:f"{i+1}. {candidates[i]['claim']['type']}",
                              key=key+"-choices-"+digest(canonical([result["snapshot"],result["question"],
                                                                   [c["claim"] for c in candidates]])))
        if st.button("Approve and replay selected findings",disabled=not chosen,key=key+"-proof"):
            try:
                snap=fresh(foundation,case,result)
                signer=signing_key()
                reports.mkdir(parents=True,exist_ok=True)
                for i in chosen:
                    bundle=build_proof(snap,candidates[i])
                    root=bundle["graph"]["nodes"][bundle["graph"]["root"]]
                    if root["status"]!="VERIFIED":
                        continue
                    path=reports/f"{uuid.uuid4()}.ptbundle"
                    sha=custody_value("PROOF_EXPORT",[s["registration"]["evidence_id"] for s in bundle["sources"]],
                                      lambda:export_bundle(path,bundle,signer),"investigation proof prepared",
                                      lambda _:path.read_bytes())
                    pub=signer.public_key().public_bytes_raw()
                    verified=replay_isolated(path,pub,sha)
                    if verified["nodes"][verified["root"]]["status"]=="VERIFIED" and not any(r["digest"]==sha for r in receipts):
                        receipts.append(dict(digest=sha,path=str(path),key=pub.hex(),claim=root["claim"]))
                    st.session_state[key+"-receipts"]=receipts
            except (OSError,ValueError,TypeError,KeyError) as exc:
                st.error(f"Proof export refused: {exc}")
    st.subheader("Replay-backed findings")
    for i,receipt in enumerate(receipts):
        st.text(describe(receipt["claim"],result["aliases"]))
        with st.expander(f"Proof {i+1} manifest digest"):
            st.text(receipt["digest"])
        st.download_button(f"Download investigation proof {i+1}",Path(receipt["path"]).read_bytes(),
                           file_name=f"investigation-{i+1}.ptbundle",key=key+f"-bundle-{i}")
    if not receipts:
        st.info("No replay-backed findings yet. You can still export an investigation report.")
    for pdf in (True,False):
        label="PDF" if pdf else "Markdown"
        st.download_button(f"Download AI investigation report ({label})",data=lambda pdf=pdf:custody_value(
            "REPORT_EXPORT",[row["evidence_id"] for row in inventory],lambda:report_bytes(foundation,case,result,inventory,receipts,pdf_renderer,pdf),
            f"AI investigation {label} prepared",lambda data:data),
            file_name="investigation."+("pdf" if pdf else "md"),
            mime="application/pdf" if pdf else "text/markdown",key=key+"-report-"+label)
