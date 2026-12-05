"""Transfer-only compact proposer. Alias expansion binds to the supplied snapshot."""
import json

from ai_assistant.gated import proposal_result
from reports.bound_proof import unique_object


def decode(raw, context):
    body = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(body, dict) or set(body) != {"refs"}:
        raise ValueError("Invalid selection envelope")
    refs = body["refs"]
    by_ref = {r["ref"]:r for r in context}
    if (not isinstance(refs,list) or len(refs)>3 or
        any(not isinstance(r,str) or r not in by_ref or by_ref[r]["source"]!="UPI" for r in refs)
        or len(set(refs))!=len(refs)):
        raise ValueError("Invalid transfer citation")
    return refs


def gated_selections(snapshot, raw, context):
    decisions = []
    retrieved = [dict(event_id=r["event_id"], transaction_id=r.get("transaction_id","")) for r in context]
    for ref in decode(raw,context):
        r = next(row for row in context if row["ref"]==ref)
        if r["case_id"] != snapshot["case_id"]:
            raise ValueError("Cross-case selection")
        claim = dict(type="TRANSFER", transaction_id=r["transaction_id"], sender=r["actor"],
                     receiver=r["target"], amount_minor=r["amount_minor"], currency=r["currency"],
                     status=r["status"])
        decisions.append(proposal_result(snapshot,dict(claim=claim,references=[r["event_id"]]),retrieved))
    return decisions

def propose_transfers(snapshot, question, *, model="gemma3:4b", transport=None):
    """Propose from a previously captured snapshot and return deterministic decisions."""
    from ai_assistant.local_model import generate
    from ai_assistant.model_config import OLLAMA_URL
    from benchmark.phase5.v2 import prompt, rank

    if not isinstance(question,str) or not 1<=len(question.strip())<=2000:
        raise ValueError("Expected a bounded transfer question")
    rows=[]
    for index,event in enumerate(sorted(snapshot["snapshot"],key=lambda e:e["event_id"])):
        detail=json.loads(event["details_json"])
        rows.append(dict(case_id=event["case_id"],event_id=event["event_id"],ref=f"r{index}",
                         time=event["event_time_utc"],source=event["source_type"],actor=event["actor"] or "",
                         target=event["target"] or "",text=(event.get("message") or "")[:240],
                         transaction_id=detail.get("transaction_id",""),status=detail.get("status",""),
                         amount_minor=event["provenance"].get("amount_minor"),currency=event["provenance"].get("currency")))
    context=rank(snapshot["case_id"],rows,question,True,4)
    choices=[r["ref"] for r in context if r["source"]=="UPI" and r["transaction_id"]]
    if not choices:
        return []
    payload=dict(model=model,stream=False,prompt=prompt(question,context),
                 format=dict(type="object",required=["refs"],additionalProperties=False,
                             properties=dict(refs=dict(type="array",maxItems=3,items=dict(type="string",enum=choices)))),
                 options=dict(temperature=0,seed=42,num_ctx=2048,num_predict=96))
    raw=(transport or generate)(OLLAMA_URL,payload)
    return gated_selections(snapshot,raw,context)
