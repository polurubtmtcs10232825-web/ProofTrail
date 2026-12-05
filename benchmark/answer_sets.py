"""Set metrics for reviewer-labelled, source-bound forensic propositions."""
from reports.bound_proof import canonical
from verify.typed_claims import instant, normal, underlying

OPERATIONS = {
    "ATOMIC": "VERIFY", "SINGLE": "DISCOVER", "MULTI": "DISCOVER",
    "AMBIGUOUS_SINGULAR": "VERIFY", "MISSING": "DISCOVER", "LEADS": "LEADS",
    "UNSUPPORTED": "UNSUPPORTED",
}


def proposition(claim, events):
    value = dict(claim)
    for field in ("sender", "receiver", "party_a", "party_b"):
        if field in value:
            value[field] = normal(value[field])
    if value.get("direction") == "EITHER":
        value["party_a"], value["party_b"] = sorted((value["party_a"], value["party_b"]))
    for field in ("start", "end"):
        if field in value:
            value[field] = instant(value[field]).isoformat()
    if value.get("clock_uncertainty_ms") == 0:
        del value["clock_uncertainty_ms"]
    for field in tuple(value):
        if field.endswith("event_id"):
            event = events[value[field]]
            if field == "event_id" and value["type"] == "TRANSFER":
                key = underlying(event)
                if key[1] == "source-id":
                    del value[field]
                    value["transaction_id"] = key[2]
                    continue
            # Preserve the observation selected in chronology, including conflicts.
            value[field] = [event["source_type"], event["provenance"]["sha256"],
                            event["provenance"]["logical_record"]]
    return canonical(value)


def set_score(expected, findings, events):
    """Each citation list specifies the complete supporting event set."""
    def records(items):
        result = {}
        for item in items:
            key = proposition(item["claim"], events)
            refs = frozenset(item["record_ids"])
            result.setdefault(key, set()).add(refs)
        return result

    gold, observed = records(expected), records(findings)
    matched = {k for k in gold.keys() & observed if gold[k] == observed[k]}
    tp = len(matched)
    fp, fn = len(observed) - tp, len(gold) - tp
    return dict(tp=tp, fp=fp, fn=fn, precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/(tp+fn) if tp+fn else None,
                f1=2*tp/(2*tp+fp+fn) if tp+fp+fn else None,
                exact_set=int(fp == fn == 0), wrong_citations=len(gold.keys() & observed)-tp,
                duplicates=len(findings)-len(observed))
