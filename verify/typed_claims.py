"""Deterministic rules over an already verified case snapshot."""
from datetime import datetime, timedelta, timezone
import json
import re
from uuid import UUID

POLICY = "record-intervals-and-source-identities-v1"
RULES = {"TRANSFER": "transfer-1", "CALL_BEFORE": "call-before-1", "TIME_ORDER": "time-order-1"}
FIELDS = {
    "TRANSFER": ({"sender", "receiver", "amount_minor", "currency", "status"},
                 {"event_id", "transaction_id", "start", "end"}),
    "CALL_BEFORE": ({"party_a", "party_b", "direction", "anchor_event_id"},
                    {"event_id", "start", "end"}),
    "TIME_ORDER": ({"first_event_id", "second_event_id"}, set()),
}


def case_uuid(case):
    if not isinstance(case, str) or str(UUID(case)) != case or UUID(case).version != 4:
        raise ValueError("Expected canonical UUIDv4")


def instant(value):
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ValueError("Explicit UTC offset required")
    return result.astimezone(timezone.utc)


def validate(case, claim):
    case_uuid(case)
    if not isinstance(claim, dict) or not isinstance(claim.get("type"), str):
        raise ValueError("Typed claim object required")
    kind = claim["type"]
    if kind not in FIELDS:
        raise KeyError(kind)
    required, optional = FIELDS[kind]
    optional = optional | {"clock_uncertainty_ms"}
    data = set(claim) - {"type"}
    if not required <= data <= required | optional:
        raise ValueError("Unexpected or missing claim fields")
    skew = claim.get("clock_uncertainty_ms", 0)
    if type(skew) is not int or not 0 <= skew <= 86_400_000:
        raise ValueError("Invalid clock uncertainty")
    for key in data - {"amount_minor", "clock_uncertainty_ms"}:
        if not isinstance(claim[key], str) or not claim[key].strip():
            raise ValueError("Nonempty string required")
        if key.endswith("event_id") and not re.fullmatch(r"[0-9A-Fa-f]{20}|[0-9a-f]{64}", claim[key]):
            raise ValueError("Malformed event ID")
    if kind == "TRANSFER":
        if type(claim["amount_minor"]) is not int or not 0 <= claim["amount_minor"] < 10**17:
            raise ValueError("Invalid minor units")
        if not re.fullmatch("[A-Z]{3}", claim["currency"]) or claim["status"] not in ("SUCCESS", "FAILED", "RECORDED"):
            raise ValueError("Invalid currency or status")
        if "event_id" in claim and "transaction_id" in claim:
            raise ValueError("Choose one exact selector")
    if kind == "CALL_BEFORE" and claim["direction"] not in ("A_TO_B", "EITHER"):
        raise ValueError("Invalid direction")
    if kind == "TIME_ORDER" and claim["first_event_id"] == claim["second_event_id"]:
        raise ValueError("Choose two events")
    if "start" in claim or "end" in claim:
        if not {"start", "end"} <= data or instant(claim["start"]) >= instant(claim["end"]):
            raise ValueError("Expected nonempty half-open time window")
    return kind


def bounds(event, skew=0):
    start = instant(event["event_time_utc"])
    precision = event["provenance"]["timestamp_precision"]
    width = {"minute": 60_000_000, "second": 1_000_000}.get(precision)
    if width is None:
        digit = int(precision.removeprefix("fraction-"))
        if not 1 <= digit <= 6:
            raise ValueError("Unknown timestamp precision")
        width = 10**(6 - digit)
    margin = timedelta(milliseconds=skew)
    return start - margin, start + timedelta(microseconds=width) + margin


def order(first, second, skew):
    low, high = bounds(first, skew)
    other_low, other_high = bounds(second, skew)
    if high <= other_low:
        return True
    if other_high <= low:
        return False
    return None


def details(event):
    return json.loads(event["details_json"])


def normal(text):
    return (text or "").strip().casefold()


def status(event):
    value = normal(details(event).get("status"))
    return {"success": "SUCCESS", "failed": "FAILED"}.get(value, "UNKNOWN")


def underlying(event):
    column = {"UPI": "transaction_id", "CDR": "call_id"}.get(event["source_type"])
    identifier = details(event).get(column, "").strip() if column else ""
    if identifier:
        return event["source_type"], "source-id", identifier
    p = event["provenance"]
    return event["source_type"], p["sha256"], p["logical_record"]


def observation(event):
    p = event["provenance"]
    return (event["event_type"], normal(event["actor"]), normal(event["target"]),
            bounds(event), p.get("amount_minor"), p.get("currency"), status(event))


def reference(event):
    p = event["provenance"]
    return dict(event_id=event["event_id"], evidence_id=event["source_evidence_id"],
                sha256=p["sha256"], logical_record=p["logical_record"], source=event["source_type"],
                parser=p["parser"], timezone=p["timezone"], time_utc=event["event_time_utc"],
                precision=p["timestamp_precision"], original_timestamp=event["original_timestamp"], actor=event["actor"], target=event["target"],
                amount_minor=p.get("amount_minor"), currency=p.get("currency"), status=status(event))


def decision(kind, verdict, reason, support=(), contradict=(), warnings=()):
    return dict(status=verdict, reason=reason, rule=RULES.get(kind), policy=POLICY,
                supporting_events=[reference(e) for e in sorted(support, key=lambda e: e["event_id"])],
                contradictory_events=[reference(e) for e in sorted(contradict, key=lambda e: e["event_id"])],
                warnings=list(warnings))


def input_error(case, claim):
    try:
        validate(case, claim)
    except KeyError:
        return decision(None, "UNSUPPORTED_TYPE", "UNKNOWN_CLAIM_TYPE")
    except (ValueError, OverflowError):
        return decision(None, "INVALID", "CLAIM_SCHEMA")
    return None


def verify(case, claim, snapshot, legacy_count=0):
    error = input_error(case, claim)
    if error:
        return error
    kind = claim["type"]
    skew = claim.get("clock_uncertainty_ms", 0)
    events = sorted(snapshot, key=lambda e: (e["event_id"], json.dumps(e, sort_keys=True)))
    if any(e["case_id"] != case for e in events):
        return decision(kind, "INTEGRITY_FAILED", "CROSS_CASE_SNAPSHOT")
    if legacy_count or any(not e.get("provenance") for e in events):
        return decision(kind, "INSUFFICIENT", "INCOMPLETE_LEGACY_LINEAGE")
    groups, by_id = {}, {}
    for event in events:
        groups.setdefault(underlying(event), []).append(event)
        by_id.setdefault(event["event_id"], []).append(event)

    def result(verdict, reason, support=(), contradict=(), warnings=()):
        return decision(kind, verdict, reason, support, contradict, warnings)

    def exact(identity):
        matches = by_id.get(identity, [])
        if len(matches) != 1:
            return None, result("AMBIGUOUS" if matches else "INSUFFICIENT",
                                "NONUNIQUE_EVENT_ID" if matches else "EVENT_NOT_FOUND", matches)
        event = matches[0]
        peers = groups[underlying(event)]
        if any(observation(peer) != observation(event) for peer in peers):
            return None, result("CONFLICTING", "SOURCE_RECORDS_DISAGREE", [event],
                                [peer for peer in peers if observation(peer) != observation(event)])
        return event, None

    if kind == "TIME_ORDER":
        first, error = exact(claim["first_event_id"])
        if error:
            return error
        second, error = exact(claim["second_event_id"])
        if error:
            return error
        if underlying(first) == underlying(second):
            return result("INSUFFICIENT", "SAME_UNDERLYING_RECORD", [first, second])
        return ordering(result, first, second, skew)

    anchor = None
    if kind == "CALL_BEFORE":
        anchor, error = exact(claim["anchor_event_id"])
        if error:
            return error
    selected = events
    if "event_id" in claim:
        event, error = exact(claim["event_id"])
        if error:
            return error
        selected = [event]
    if "transaction_id" in claim:
        selected = groups.get(("UPI", "source-id", claim["transaction_id"]), [])

    explicit = "event_id" in claim or "transaction_id" in claim
    candidates, negatives, uncertain = {}, [], []
    for event in selected:
        p = event["provenance"]
        pair = normal(event["actor"]), normal(event["target"])
        if kind == "TRANSFER":
            match = (event["source_type"] == "UPI" and event["event_type"] == "TRANSFER"
                     and pair == (normal(claim["sender"]), normal(claim["receiver"]))
                     and p.get("amount_minor") == claim["amount_minor"]
                     and p.get("currency") == claim["currency"])
        else:
            parties = normal(claim["party_a"]), normal(claim["party_b"])
            match = (event["source_type"] == "CDR" and event["event_type"] == "CALL"
                     and (pair == parties or claim["direction"] == "EITHER" and pair[::-1] == parties))
        if not match:
            negatives.append(event)
            continue
        if "start" in claim:
            low, high = bounds(event, skew)
            start, end = instant(claim["start"]), instant(claim["end"])
            if high <= start or end <= low:
                negatives.append(event)
                continue
            if low < start or end < high:
                uncertain.append(event)
                continue
        key = underlying(event)
        peers = groups[key]
        if any(observation(peer) != observation(event) for peer in peers):
            return result("CONFLICTING", "SOURCE_RECORDS_DISAGREE", [event],
                          [peer for peer in peers if observation(peer) != observation(event)])
        if kind == "TRANSFER" and claim["status"] != "RECORDED":
            if status(event) == "UNKNOWN":
                uncertain.append(event)
                continue
            if status(event) != claim["status"]:
                negatives.append(event)
                continue
        if anchor:
            relation = order(event, anchor, skew)
            if relation is None:
                uncertain.append(event)
                continue
            if not relation:
                negatives.append(event)
                continue
        candidates[key] = [e for e in peers]
    if explicit and selected:
        peers = groups[underlying(selected[0])]
        contradictions = [e for e in peers if observation(e) != observation(peers[0])]
        if contradictions:
            return result("CONFLICTING", "SOURCE_RECORDS_DISAGREE", peers[:1], contradictions)
    matches = [e for group in candidates.values() for e in group]
    if len(candidates) > 1:
        return result("AMBIGUOUS", "MULTIPLE_UNDERLYING_MATCHES", matches)
    if matches and any(underlying(e) not in candidates for e in uncertain):
        return result("AMBIGUOUS", "ADDITIONAL_UNCERTAIN_MATCHES", matches + uncertain)
    if matches:
        return result("VERIFIED", "SCOPED_MATCH", matches, warnings=(
            ["DUPLICATE_RECORDS_NOT_CORROBORATION"] if len(matches) > 1 else []))
    if uncertain:
        return result("INSUFFICIENT", "UNCERTAIN_STATUS_TIME_OR_SCOPE", uncertain)
    if explicit and negatives:
        return result("REFUTED", "EXACT_RECORD_CONTRADICTS", contradict=negatives)
    return result("INSUFFICIENT", "NO_SCOPED_MATCH")


def ordering(result, first, second, skew):
    value = order(first, second, skew)
    if value is None:
        return result("INSUFFICIENT", "TIME_INTERVALS_OVERLAP", [first, second])
    if value:
        return result("VERIFIED", "STRICTLY_BEFORE", [first, second])
    return result("REFUTED", "STRICTLY_AFTER", contradict=[first, second])

