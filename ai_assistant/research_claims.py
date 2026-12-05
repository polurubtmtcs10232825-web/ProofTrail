"""Verify typed research-mode proposals against a captured source-bound case."""
from ai_assistant.gated import evaluate
from benchmark.phase5.expanded import materialize


def verify_proposals(snapshot, raw, packet, alias_to_id):
    events = {event["event_id"]:event for event in snapshot["snapshot"]}
    if any(event_id not in events for event_id in alias_to_id.values()):
        raise ValueError("Alias points outside the captured snapshot")
    bindings = {alias:events[event_id] for alias,event_id in alias_to_id.items()}
    claims = materialize(snapshot["case_id"],raw,packet,bindings)
    return [dict(claim=claim,decision=evaluate(snapshot,claim)) for claim in claims]
