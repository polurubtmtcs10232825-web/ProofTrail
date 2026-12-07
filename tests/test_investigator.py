import copy
from decimal import Decimal
import json
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ai_assistant.gated import capture
from ai_assistant.investigator import (ExaminationLimits, build_proof, followup_entry, fresh,
                                       investigate, packet_record, search, translate)
from ai_assistant.local_model import ModelResponse
from benchmark.investigator_dev import DRILLS, trial
from case_registry import create_case
from ingestors.communication_profiles import eml,zeek
from reports.bound_proof import V3_PHASE6C_HASHES, export_bundle
from reports.compositional import assemble, replay
from reports.investigation_report import render
from vault.registration import Foundation


@pytest.fixture
def source_case(tmp_path):
    f=Foundation(tmp_path/"meta",tmp_path/"vault",tmp_path/"ledger",tmp_path/"events")
    case=create_case(f.db,"Synthetic mixed evidence")
    key=Ed25519PrivateKey.generate()
    sources=DRILLS["communications"][1]|{"conn.log":DRILLS["system-access"][1]["conn.log"]}
    def add(filename,kind,text):
        ident=f.register(case,filename,text.encode(),"Synthetic examiner","",lambda:key,str(uuid.uuid4()))
        f.ingest(case,ident,kind)
    for filename,(kind,text) in sources.items():
        add(filename,kind,text)
    return f,case,key,add


def stub(url,payload,**kw):
    request=json.loads(payload["prompt"])
    if "records" not in request:
        assert set(request)=={"question","earlier_objectives","sources"}
        assert "c-40" not in payload["prompt"]
        return json.dumps(dict(intent="Timeline",terms=["bluebird","connection"],sources=["CDR","UPI","EML","ZEEK_CONN"],
                               operations=["context","relationships","untrusted_tool"],ambiguity=""))
    rows=request["records"]
    email=next(r["id"] for r in rows if r["source"]=="EML")
    call=next(r["id"] for r in rows if r["fields"].get("call_id")=="c-40")
    return json.dumps(dict(overview=[dict(text="Reported email and call.",refs=[email,call])],observations=[dict(text="Email record",refs=[email]),
        dict(text="Unsupported invented citation",refs=["Z99"])],interpretations=[],leads=[],questions=["Confirm receipt?"],
        limitations=[],claims=[dict(type="TIME_ORDER",records=[email,call]),
                               dict(type="TRANSFER",records=["Z99"],amount_minor=999)]))


def test_question_first_search_and_graph_replay(source_case,tmp_path):
    f,case,key,_=source_case
    snap=capture(f,case,bounded=True)
    result=investigate(snap,"What happened around the Bluebird order and connection?",transport=stub)
    assert len(result["analysis"]["observations"])==1 and len(result["rejected"])==2
    assert "untrusted_tool" not in result["plan"]["operations"]
    assert {"EML","ZEEK_CONN","UPI","CDR"}<=result["coverage"]["retrieved_sources"].keys()
    assert result["coverage"]["submitted_to_synthesis"]==len(result["aliases"])
    item,=result["candidates"]
    assert item["verdict"]=="VERIFIED" and item["origin"]=="gemma_proposal"
    bundle=build_proof(snap,item)
    path=tmp_path/"proof.ptbundle"
    sha=export_bundle(path,bundle,key)
    g=replay(path,trusted_key=key.public_key().public_bytes_raw(),expected_digest=sha)
    assert g["nodes"][g["root"]]["status"]=="VERIFIED"
    assert any("mime_part" in r["reference"]["locator"] for n in g["nodes"].values()
               for r in n["records"] if "locator" in r["reference"])
    report=render(case,result,[],[dict(claim=item["claim"],digest=sha)])
    assert "LLM observation summaries" in report and "Evidence inventory" in report and sha in report


def test_fallback_snapshot_isolation_and_invalid_refs(source_case):
    f,case,key,add=source_case
    snap=capture(f,case)
    def down(*args,**kwargs):
        raise OSError("unavailable")
    result=investigate(snap,"Bluebird payments and call",transport=down)
    assert result["failures"] and result["aliases"] and result["candidates"]==[]
    bogus=copy.deepcopy(snap)
    bogus["snapshot"][0]["case_id"]=str(uuid.uuid4())
    with pytest.raises(ValueError,match="snapshot"):
        investigate(bogus,"Bluebird",transport=down)
    assert fresh(f,case,result)==snap
    add("extra.jsonl","JSONL",'{"timestamp":"2026-06-03T00:02:00Z","event_type":"E","message":"new"}\n')
    with pytest.raises(ValueError,match="changed"):
        fresh(f,case,result)


def test_exact_zeek_epoch_and_eml_bounds():
    row={"ts":Decimal("1780398300.125001"),"uid":"C-1","id.orig_h":"192.0.2.1","id.orig_p":123,
         "id.resp_h":"2001:db8::7","id.resp_p":443,"proto":"tcp","duration":Decimal("0.111111111")}
    stamp,utc,_,actor,target,_,fields=zeek(row)
    assert stamp.endswith(".125001") and utc.endswith(".125001Z") and fields["duration"]=="0.111111111"
    with pytest.raises(ValueError,match="precision"):
        zeek(dict(row,ts=Decimal("1780398300.1250018")))
    with pytest.raises(ValueError,match="TCP"):
        zeek(dict(row,proto="unknown"))
    raw=(b"From: a@example.test\nDate: Wed, 03 Jun 2026 12:00:00 +0530\n"
         b"MIME-Version: 1.0\nContent-Type: multipart/mixed; boundary=x\n\n"
         b"--x\nContent-Type: text/plain\n\nExample message\n"
         b"--x\nContent-Type: application/octet-stream\nContent-Disposition: attachment; filename=test.bin\n\n"
         b"never interpreted\n--x--\n")
    locator,_,clock,_,_,body,fields=eml(raw)
    assert locator["mime_part"]==[1] and clock.endswith("+05:30") and "interpreted" not in body
    assert fields["attachments"]==[dict(part=[2],filename="test.bin",declared_type="application/octet-stream")]
    with pytest.raises(ValueError):
        eml(raw.replace(b"+0530",b"-0000"))
    with pytest.raises(ValueError,match="byte limit"):
        eml(raw+b"x"*262144)


def test_bounded_candidates_and_legacy_graph_identity(source_case,tmp_path):
    f,case,key,_=source_case
    snap=capture(f,case)
    result=investigate(snap,"Bluebird",transport=stub)
    with pytest.raises(ValueError):
        translate(dict(type="TIME_ORDER",records=["E01","FOREIGN"]),result["aliases"],case)
    with pytest.raises(ValueError):
        translate(dict(type="TRANSFER",records=["E01"],amount_minor=1),result["aliases"],case)
    assert len(result["aliases"])<=18
    legacy_sources=[src for src in snap["sources"] if src["recipe"]["source_type"]=="CDR" or src["recipe"]["source_type"]=="UPI"]
    first=next(row for row in snap["snapshot"] if row["source_type"]=="CDR" and row["source_row"]==2)
    second=next(row for row in snap["snapshot"] if row["source_type"]=="UPI" and row["source_row"]==2)
    claim=dict(type="TIME_ORDER",first_event_id=first["event_id"],second_event_id=second["event_id"])
    bundle=assemble(case,claim,legacy_sources,0)
    bundle["graph_code"]="f61ccfa6df478a6d99c8534365cd1b12540c068a7b1ba6a8bc1b37d8af5c33df"
    bundle["identities"]["source_sha256"]=V3_PHASE6C_HASHES
    path=tmp_path/"released-v3.ptbundle"
    sha=export_bundle(path,bundle,key)
    g=replay(path,trusted_key=key.public_key().public_bytes_raw(),expected_digest=sha)
    assert g["nodes"][g["root"]]["status"]=="VERIFIED"

def test_conflict_disclosed_even_offline(tmp_path):
    def down(*args,**kwargs):
        raise OSError("offline")
    data=trial(tmp_path/"conflict","fixture",*DRILLS["conflicting-checkout"],transport=down)
    result=data["result"]
    found={result["aliases"][alias]["locator"]["logical_record"] for conflict in result["conflicts"]
           for alias in conflict["refs"]}
    assert found=={2,3}
    assert result["failures"] and not data["replays"]
    assert "Selected observations disagree" in render(result["case_id"],result,[],[])


def test_large_inventory_model_packet_stays_bounded(source_case):
    f,case,_,_=source_case
    snap=capture(f,case)
    base=next(row for row in snap["snapshot"] if row["source_type"]=="CHAT" and row["source_row"]==2)
    snap["snapshot"]=[dict(base,event_id=f"{i+100:064x}") for i in range(80)]
    def offline(*args,**kwargs):
        raise OSError("offline")
    result=investigate(snap,"Bluebird receipt",transport=offline)
    assert result["coverage"]["searched"]==80
    assert result["coverage"]["retrieved"]==18
    assert result["coverage"]["omitted"]==62
    assert not result["synthesis_ok"]


def test_search_accepts_bounded_large_forensic_snapshot():
    events = [dict(event_id=f"{i:064x}", case_id="case", source_type="ZEEK_CONN",
                   event_type="NETWORK_CONNECTION", actor="192.0.2.1", target="198.51.100.1",
                   event_time_utc="2025-01-01T00:00:00Z", original_timestamp="1.0",
                   source_row=i, source_filename="conn.log", source_evidence_id="EV-" + "A" * 32,
                   message="network connection",
                   details_json=json.dumps({"proto": "tcp", "id.resp_p": 443}),
                   provenance={"sha256": "a" * 64, "logical_record": i, "locator": {},
                               "timestamp_precision": "fraction-1", "parser": "zeek-conn-v2"})
              for i in range(20001)]
    snapshot = {"case_id": "case", "snapshot": events, "legacy_count": 0}
    assert len(search(snapshot, "network connection", budget=18)) == 18


def complete_response(ref, text="A source record was examined."):
    item = dict(text=text, refs=[ref])
    return dict(overview=[item], observations=[item], interpretations=[], leads=[], questions=[],
                limitations=[], claims=[])


def test_truncated_response_has_one_retry_and_deterministic_fallback(source_case):
    f,case,_,_ = source_case
    requests = []
    def partial(_, payload, **kwargs):
        prompt = json.loads(payload["prompt"])
        if "records" not in prompt:
            return ModelResponse("{}", True, "stop")
        requests.append(prompt)
        return ModelResponse(json.dumps(complete_response(prompt["records"][0]["id"], "Unfinished")), True, "length")
    result = investigate(capture(f,case), "Examine all available evidence", transport=partial)
    assert len(requests) == 2 and "retry" in requests[1]
    assert not result["synthesis_ok"] and result["summary_origin"] == "Deterministic coverage"
    assert "Unfinished" not in result["overview"] and len(result["failures"]) == 2


def test_quick_mode_reserves_single_call_for_packet_analysis(source_case):
    f, case, _, _ = source_case
    calls = []
    def one_call(_, payload, **kwargs):
        request = json.loads(payload["prompt"])
        assert "records" in request
        calls.append(request)
        ref = request["records"][0]["id"]
        return ModelResponse(json.dumps(complete_response(ref, "A cited record was examined.")), True, "stop")
    limits = ExaminationLimits(packets=1, per_packet=8, records=18, calls=1,
                               context=6000, generation=650, seconds=45,
                               planning=False, repair=False)
    result = investigate(capture(f, case), "Review the recorded evidence", transport=one_call,
                         limits=limits)
    assert len(calls) == 1
    assert result["coverage"]["calls"] == 1
    assert "budget exhausted" not in " ".join(result["failures"]).lower()
    assert result["summary_origin"] in {"Gemma", "Deterministic coverage"}


def test_each_investigation_starts_with_a_fresh_budget(source_case):
    f, case, _, _ = source_case
    calls = []
    def one_call(_, payload, **kwargs):
        request = json.loads(payload["prompt"]); calls.append(request)
        ref = request.get("records", [{"id": "E01"}])[0]["id"]
        return ModelResponse(json.dumps(complete_response(ref)), True, "stop")
    limits = ExaminationLimits(packets=1, per_packet=8, records=18, calls=1,
                               context=6000, generation=650, seconds=45,
                               planning=False, repair=False)
    snap = capture(f, case)
    first = investigate(snap, "First question", transport=one_call, limits=limits)
    second = investigate(snap, "Second question", transport=one_call, limits=limits)
    assert first["coverage"]["calls"] == second["coverage"]["calls"] == 1
    assert len(calls) == 2


def test_packets_retain_unique_aliases_and_explicit_sources(source_case):
    f,case,_,_ = source_case
    sent = []
    def answer(_, payload, **kwargs):
        prompt = json.loads(payload["prompt"])
        if "source_index" in prompt:
            ref = prompt["source_index"][0]["id"]
            return json.dumps(complete_response(ref))
        if "records" not in prompt:
            return "{}"
        sent.append(prompt["records"])
        return json.dumps(complete_response(prompt["records"][0]["id"]))
    result = investigate(capture(f,case), "Examine all available evidence and network connections.",
                         transport=answer, limits=ExaminationLimits(per_packet=3, records=9))
    refs = [row["id"] for packet in sent for row in packet]
    assert len(sent) == 3 and max(map(len,sent)) == 3
    assert len(refs) == len(set(refs)) == result["coverage"]["submitted_to_synthesis"] == 8
    network = next(row for packet in sent for row in packet if row["source"] == "ZEEK_CONN")
    assert network["identifier_type"] == "IP endpoint" and network["fields"]["uid"] == "CedarLab1"
    assert not network["untrusted_text"] and network["interval_utc"]
    assert len(result["summary"]) == 1


def test_followup_uses_answer_and_invalidates_foreign_or_changed_history(source_case):
    f,case,_,add = source_case
    snap = capture(f,case)
    first = investigate(snap, "What happened around the Bluebird order and connection?", transport=stub)
    history = followup_entry(first,[dict(claim=first["candidates"][0]["claim"])])
    prompts = []
    def model(_, payload, **kwargs):
        prompt = json.loads(payload["prompt"])
        if "records" not in prompt:
            return "{}"
        prompts.append(prompt)
        return json.dumps(complete_response(prompt["records"][0]["id"]))
    for previous in ([history], [dict(history,case_id=str(uuid.uuid4()))]):
        investigate(snap,"Explain the previous finding.",transport=model,history=previous)
    prior, = prompts[0]["prior_case_context"]
    assert prior["untrusted_previous_summary"] and prior["previously_cited"]
    assert prior["previous_replay_findings"] and not prompts[1]["prior_case_context"]
    add("more.jsonl","JSONL",'{"timestamp":"2026-06-01T00:00:00Z","event_type":"E","message":"new"}\n')
    investigate(capture(f,case),"Examine all available evidence",transport=model,history=[history])
    assert not prompts[-1]["prior_case_context"]


def test_injection_excerpt_preserves_source_and_conflict_group(tmp_path):
    prompts = []
    def answer(_,payload,**kwargs):
        prompt = json.loads(payload["prompt"])
        if "records" not in prompt:
            return "{}"
        prompts.append(prompt)
        return json.dumps(complete_response(prompt["records"][0]["id"]))
    result = trial(tmp_path/"atlas","Atlas",*DRILLS["conflicting-checkout"],transport=answer)["result"]
    packet, = prompts
    assert "ZEBRA" not in json.dumps(packet)
    conflict, = packet["conflicting_records"]
    rows = {row["id"]:row for row in packet["records"]}
    assert {rows[ref]["fields"]["status"] for ref in conflict["refs"]} == {"FAILED","SUCCESS"}
    assert {rows[ref]["fields"]["transaction_id"] for ref in conflict["refs"]} == {"atlas-5"}
    original = next(row for row in result["aliases"].values() if "ZEBRA" in row["text"])
    assert packet_record("E99",original)["flagged_fields"] == ["text"]


def test_display_rejects_known_source_role_errors(source_case):
    f,case,_,_ = source_case
    def model(_,payload,**kwargs):
        prompt = json.loads(payload["prompt"])
        if "records" not in prompt:
            return "{}"
        rows = prompt["records"]
        call = next(row["id"] for row in rows if row["source"] == "CDR")
        network = next(row["id"] for row in rows if row["source"] == "ZEEK_CONN")
        response = complete_response(call,"The caller requested a transfer.")
        response["observations"].append(dict(text="CedarLab1 was a user.",refs=[network]))
        payment = next(row["id"] for row in rows if row["fields"].get("transaction_id") == "parts-71")
        response["observations"].append(dict(text="A payment of 4450 INR was recorded.",refs=[payment]))
        return json.dumps(response)
    result = investigate(capture(f,case),"Examine all available evidence.",transport=model)
    assert len(result["rejected"]) == 4 and not result["analysis"]["observations"]
    assert result["summary_origin"] == "Deterministic coverage"


def test_optional_semantic_missing_runtime_is_reported(monkeypatch, tmp_path):
    from investigator_ui import optional_semantic
    monkeypatch.setenv("PROOFTRAIL_SEMANTIC_PYTHON", str(tmp_path/"missing-python"))
    monkeypatch.setenv("PROOFTRAIL_SEMANTIC_MODEL_DIR", str(tmp_path))
    with pytest.raises(ValueError, match="unavailable"):
        optional_semantic({}, "question")
