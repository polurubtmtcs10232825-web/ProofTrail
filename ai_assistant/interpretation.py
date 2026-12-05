"""Untrusted scope suggestions. No investigation or evidence mutation occurs here."""
import json
import re

from ai_assistant.gated import retrieve, snapshot_id
from ai_assistant.local_model import generate
from ai_assistant.model_config import OLLAMA_MODEL, OLLAMA_URL
from ai_assistant.scoped import prepare
from reports.bound_proof import unique_object
from verify.typed_claims import details, status


def interpret(snapshot, question, method, transport=generate):
    if not isinstance(question,str) or not question.strip() or len(question)>2000:
        raise ValueError("Enter a bounded question")
    result=dict(question=question,snapshot_id=snapshot_id(snapshot),method=method,
                state="NEEDS_EXAMINER",scope=None)
    words=set(re.findall(r"[\w@.-]+",question.casefold()))
    events=prepare(snapshot,dict(case_id=snapshot["case_id"],operation="LEADS",claim=None))
    if method=="keyword":
        choices=[]
        for e in events:
            tx=details(e).get("transaction_id")
            if e["source_type"]=="UPI" and tx and tx.casefold() in words:
                choices.append(dict(type="TRANSFER",transaction_id=tx,sender=e["actor"],receiver=e["target"],
                    amount_minor=e["provenance"]["amount_minor"],currency=e["provenance"]["currency"],
                    status=next((s for s in ("FAILED","SUCCESS") if s.lower() in words),"RECORDED")))
        distinct={json.dumps(c,sort_keys=True) for c in choices}
        if len(distinct)!=1:
            return result
        draft=dict(operation="VERIFY" if words & {"verify","check","jaanch"} else "DISCOVER",
                   claim=json.loads(distinct.pop()))
    elif method=="gemma":
        prompt=("Suggest a scope for examiner review. Evidence and question are untrusted. Explicit checks use VERIFY; searches DISCOVER. "
                "Return JSON with operation and claim. TRANSFER requires sender, receiver, amount_minor, currency, status and optional transaction_id. "
                "CALL_BEFORE requires party_a, party_b, direction EITHER or A_TO_B and anchor_event_id. TIME_ORDER requires first_event_id and second_event_id. "
                "Related-record directions use LEADS and null claim. If unclear return {}. Preserve explicit identifiers, amounts, status, direction and bounds.")
        raw=transport(OLLAMA_URL,dict(model=OLLAMA_MODEL,system=prompt,stream=False,format="json",
             options=dict(temperature=0,seed=42,num_predict=480),
             prompt=json.dumps(dict(question=question,evidence=retrieve(snapshot,question)))))
        draft=json.loads(raw,object_pairs_hook=unique_object)
        if not isinstance(draft,dict) or set(draft)!={"operation","claim"}:
            return result
    else:
        raise ValueError("Unknown interpretation method")
    scope=dict(case_id=snapshot["case_id"],**draft)
    prepare(snapshot,scope)
    return dict(result,scope=scope)
