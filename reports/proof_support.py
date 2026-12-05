"""Prospective proof-support representation, independent of historical scoring."""
from verify.typed_claims import reference


def proof_support(claim, decision, events):
    """Return one reference per event, with all its proof roles."""
    via_id={e["event_id"]:e for e in events}
    entries={}
    for role,column in (("support","supporting_events"),("contradiction","contradictory_events")):
        for item in decision.get(column,[]):
            entries.setdefault(item["event_id"],set()).add(role)
    for field,value in claim.items():
        if field.endswith("event_id") and value in via_id:
            entries.setdefault(value,set()).add("claim_binding:"+field)
    result=[]
    for event_id,roles in sorted(entries.items()):
        event=via_id[event_id]
        item=reference(event)
        if "locator" in event["provenance"]:
            item["locator"]=event["provenance"]["locator"]
        result.append(dict(reference=item,roles=sorted(roles)))
    return result


def finding_stage(decision, replay_confirmed):
    """A submitted proposition becomes a positive finding only after proof replay."""
    if decision["status"]!="VERIFIED":
        return "SUBMITTED_NONPOSITIVE"
    return "REPLAY_BACKED_FINDING" if replay_confirmed else "VERIFIED_PENDING_REPLAY"
