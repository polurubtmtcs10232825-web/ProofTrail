"""Examiner-scoped discovery and proposal comparison over a captured case."""
from collections import Counter, defaultdict
from time import perf_counter
import http.client
import json

from ai_assistant import model_config
from ai_assistant.gated import SYSTEM, evaluate, retrieve, schema, snapshot_id
from ai_assistant.local_model import MAX_RESPONSE, generate
from reports.bound_proof import canonical, unique_object
from verify.typed_claims import (RULES, bounds, case_uuid, details, instant, normal,
                                 observation, reference, status, underlying, validate)

MAX_EVENTS = 2000
MAX_CANDIDATES = 32
RULE = "scoped-discovery-v1"


def prepare(snapshot, scope):
    if not isinstance(scope, dict) or set(scope) != {"case_id", "operation", "claim"}:
        raise ValueError("Examiner-confirmed typed scope is required")
    case = scope["case_id"]
    case_uuid(case)
    if case != snapshot["case_id"]:
        raise ValueError("Scope belongs to a different case")
    operation = scope["operation"]
    if operation not in ("VERIFY", "DISCOVER", "LEADS"):
        raise ValueError("Unsupported operation")
    events = snapshot["snapshot"]
    if len(events) > MAX_EVENTS:
        raise ValueError("Snapshot exceeds scoped investigation budget")
    if any(e["case_id"] != case for e in events):
        raise ValueError("Foreign event in snapshot")
    by_id = {e["event_id"]: e for e in events}
    if len(by_id) != len(events):
        raise ValueError("Ambiguous event IDs in snapshot")
    claim = scope["claim"]
    if operation == "LEADS":
        if claim is not None:
            raise ValueError("Lead requests have no atomic scope")
        return events
    validate(case, claim)
    if any(v not in by_id for k,v in claim.items() if k.endswith("event_id")):
        raise ValueError("Event identifier missing from selected case")
    return events


def matching(events, claim):
    """Select plausible records. The verifier decides status, conflict and time order."""
    groups = defaultdict(list)
    for e in events:
        groups[underlying(e)].append(e)
    kind = claim["type"]
    for key in sorted(groups):
        peers = groups[key]
        eligible = []
        for e in peers:
            if "event_id" in claim and e["event_id"] != claim["event_id"]:
                continue
            if "transaction_id" in claim and key != ("UPI","source-id",claim["transaction_id"]):
                continue
            party = (normal(e["actor"]), normal(e["target"]))
            p = e["provenance"]
            if kind == "TRANSFER":
                if (e["source_type"] != "UPI" or party != (normal(claim["sender"]),normal(claim["receiver"]))
                        or p.get("amount_minor") != claim["amount_minor"] or p.get("currency") != claim["currency"]):
                    continue
            else:
                target = normal(claim["party_a"]), normal(claim["party_b"])
                if e["source_type"] != "CDR" or not (party == target or claim["direction"] == "EITHER" and party[::-1] == target):
                    continue
            if "start" in claim:
                lower,upper = bounds(e,claim.get("clock_uncertainty_ms",0))
                if upper <= instant(claim["start"]) or lower >= instant(claim["end"]):
                    continue
            eligible.append(e)
        if eligible:
            yield peers, min(eligible,key=lambda e:e["event_id"])


def discover_claims(events, claim):
    if claim["type"] == "TIME_ORDER" or "event_id" in claim or "transaction_id" in claim:
        return [claim], False
    # Preserve the existing verifier's ambiguity semantics for existential CALL_BEFORE.
    if claim["type"] == "CALL_BEFORE":
        return [claim], False
    result = []
    for peers,event in matching(events, claim):
        conflicting = len({observation(e) for e in peers}) > 1
        if not conflicting and claim["status"] not in ("RECORDED",status(event)):
            continue
        if len(result) == MAX_CANDIDATES:
            return result, True
        result.append(dict(claim,event_id=event["event_id"]))
    return result, False


def identity(events, claim):
    # Exact transaction IDs and a cited observation of that transaction describe
    # the same proposition when all non-selector fields match.
    if claim["type"] == "TRANSFER" and "event_id" in claim:
        event = events[claim["event_id"]]
        key = underlying(event)
        if key[1] == "source-id":
            claim = {k:v for k,v in claim.items() if k != "event_id"}
            claim["transaction_id"] = key[2]
    return canonical(claim)


def run_scope(snapshot, scope, mode, question="", *, transport=None, timings=None):
    if mode not in ("AI","DETERMINISTIC","COMBINED") or not isinstance(question,str) or len(question)>2000:
        raise ValueError("Invalid mode or question")
    events = prepare(snapshot,scope)
    claim = scope["claim"]
    case = scope["case_id"]
    report = dict(case_id=case, snapshot_id=snapshot_id(snapshot), scope=scope, question=question,
                  mode=mode, config={"model":model_config.OLLAMA_MODEL,"rule":RULE,"prompt":"scoped-v1"},
                  retrieved=[], proposals=[], rejected=[], model_error=None, narrative="",
                  patterns={"leads":[]}, omission_check={}, limited=False)
    if scope["operation"] == "LEADS":
        from ai_assistant.patterns import discover, transfer_paths
        report["patterns"] = discover(events)
        for lead in report["patterns"]["leads"]:
            lead.pop("atomic_claims")
            lead["atomic_findings"] = []
        report["patterns"]["leads"].extend(transfer_paths(events))
        return report
    by_id = {e["event_id"]:e for e in events}
    permitted, report["limited"] = ([claim],False) if scope["operation"]=="VERIFY" else discover_claims(events,claim)
    deduplicate = scope["operation"]=="DISCOVER" and not ({"event_id","transaction_id"} & claim.keys())

    def key_for(value):
        return identity(by_id,value) if deduplicate else canonical(value)

    allowed = {key_for(c):c for c in permitted}
    candidates = {}

    def add(candidate, origin, refs):
        # Run the examiner-approved spelling so all arms replay the same claim.
        key = key_for(candidate)
        if key not in allowed:
            raise ValueError("Proposal changes approved scope")
        item = candidates.setdefault(key,dict(claim=allowed[key], origins=[], evidence_references={}))
        if origin not in item["origins"]:
            item["origins"].append(origin)
        prior = {e["event_id"] for e in item["evidence_references"].get(origin,[])}
        item["evidence_references"][origin] = [reference(by_id[i]) for i in sorted(prior | set(refs))]

    if mode != "AI":
        for candidate in permitted:
            add(candidate,"examiner" if scope["operation"]=="VERIFY" else RULE,
                [v for k,v in candidate.items() if k.endswith("event_id")])
    if mode != "DETERMINISTIC":
        started = perf_counter()
        retrieved = retrieve(snapshot,question+" "+json.dumps(claim))
        if timings is not None:
            timings["retrieval"] += perf_counter()-started
        report["retrieved"] = retrieved
        ids = {e["event_id"] for e in retrieved}
        payload = dict(model=model_config.OLLAMA_MODEL, system=SYSTEM+
                       " Respect the confirmed typed scope. Never change its fields.",
                       prompt=json.dumps(dict(question=question, scope=scope, evidence=retrieved)),
                       format=schema(sorted(ids)),stream=False,
                       options=dict(temperature=0,seed=42,num_predict=900,num_ctx=8192))
        try:
            if not ids:
                raise ValueError("No retrieved evidence")
            raw = (transport or generate)(model_config.OLLAMA_URL,payload)
            if not isinstance(raw,str) or len(raw.encode())>MAX_RESPONSE:
                raise ValueError("Output bound exceeded")
            report["raw_response"] = raw
            answer = json.loads(raw,object_pairs_hook=unique_object)
            if not isinstance(answer,dict) or not isinstance(answer.get("proposals"),list) or len(answer["proposals"])>8:
                raise ValueError("Invalid proposal envelope")
            for item in answer["proposals"]:
                try:
                    proposed,refs = item["claim"],item["references"]
                    validate(case,proposed)
                    exact = {v for k,v in proposed.items() if k.endswith("event_id")}
                    if (not isinstance(refs,list) or not refs or not set(refs)<=ids or not exact<=set(refs)
                            or ("transaction_id" in proposed and not any(details(by_id[r]).get("transaction_id")==proposed["transaction_id"] for r in refs))):
                        raise ValueError("Unavailable or unrelated citation")
                    add(proposed,"ai",refs)
                except (KeyError, TypeError, ValueError) as exc:
                    report["rejected"].append(dict(item=item,reason=str(exc)))
        except (ValueError, OSError, http.client.HTTPException, RecursionError) as exc:
            report["model_error"] = str(exc)
    for key,item in sorted(candidates.items()):
        started = perf_counter()
        item["decision"] = evaluate(snapshot,item["claim"])
        if timings is not None:
            timings["verification"] += perf_counter()-started
        if "ai" in item["origins"] and item["decision"]["status"]=="VERIFIED":
            cited = {r["event_id"] for r in item["evidence_references"]["ai"]}
            support = {r["event_id"] for r in item["decision"]["supporting_events"]}
            if not cited & support:
                report["rejected"].append(dict(item=item["claim"],reason="AI citation does not support proposition"))
                item["origins"].remove("ai")
                del item["evidence_references"]["ai"]
                if not item["origins"]:
                    continue
        item["rule"] = RULES[item["claim"]["type"]]
        report["proposals"].append(item)
    report["omission_check"] = dict(Counter("+".join(i["origins"]) for i in report["proposals"]))
    return report

def related_records(snapshot, anchor_id, minutes=30):
    """Return bounded observations sharing an exact identifier near an anchor."""
    if type(minutes) is not int or not 1<=minutes<=1440:
        raise ValueError("Invalid relationship window")
    from datetime import timedelta
    events = prepare(snapshot,dict(case_id=snapshot["case_id"],operation="LEADS",claim=None))
    anchor = next((e for e in events if e["event_id"]==anchor_id),None)
    if anchor is None:
        raise ValueError("Anchor absent from selected case")
    low,high = bounds(anchor)
    margin = timedelta(minutes=minutes)
    identifiers = {normal(anchor["actor"]),normal(anchor["target"])}-{""}
    matches = {}
    for event in sorted(events,key=lambda e:(bounds(e)[0],e["event_id"])):
        if event["event_id"]==anchor_id:
            continue
        if identifiers & {normal(event["actor"]),normal(event["target"])}:
            start,end = bounds(event)
            if start < high+margin and end > low-margin:
                matches.setdefault((underlying(event),observation(event)),reference(event))
    return dict(status="UNVERIFIED_LEAD", references=list(matches.values())[:MAX_CANDIDATES],
                limited=len(matches)>MAX_CANDIDATES)
