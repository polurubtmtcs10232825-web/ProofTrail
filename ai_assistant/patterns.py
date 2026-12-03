"""Bounded, deterministic investigative leads over case-bound records."""
from collections import defaultdict
from datetime import timedelta

from verify.typed_claims import bounds, normal, observation, reference, status, underlying

MAX_EVENTS = 2000
MAX_LEADS = 40


def atomic_transfer(event):
    return dict(type="TRANSFER", event_id=event["event_id"], sender=event["actor"],
                receiver=event["target"], amount_minor=event["provenance"]["amount_minor"],
                currency=event["provenance"]["currency"], status="SUCCESS")


def discover(events, *, window_minutes=30, minimum_parties=2):
    if type(window_minutes) is not int or not 1 <= window_minutes <= 1440:
        raise ValueError("Pattern window must be 1 to 1440 minutes")
    if type(minimum_parties) is not int or not 2 <= minimum_parties <= 20:
        raise ValueError("Minimum distinct parties must be 2 to 20")
    groups = defaultdict(list)
    for event in events:
        if event["source_type"] in {"UPI", "CDR"}:
            groups[underlying(event)].append(event)
    distinct = []
    for peers in groups.values():
        first = min(peers, key=lambda e: e["event_id"])
        if all(observation(e) == observation(first) for e in peers):
            if first["source_type"] == "CDR" or (status(first) == "SUCCESS"
                                                 and first["provenance"]["amount_minor"] > 0):
                distinct.append(first)
    intervals = {event["event_id"]: bounds(event) for event in distinct}
    def interval(event):
        return intervals[event["event_id"]]

    distinct.sort(key=lambda e: (interval(e)[0], e["event_id"]))
    limited = len(distinct) > MAX_EVENTS
    payments, calls = [], []
    for event in distinct[-MAX_EVENTS:]:
        (payments if event["source_type"] == "UPI" else calls).append(event)
    window = timedelta(minutes=window_minutes)
    leads = []

    def parties(event):
        return normal(event["actor"]), normal(event["target"])

    def add(kind, events, claims):
        if sum(lead["kind"] == kind for lead in leads) < MAX_LEADS // 4:
            leads.append(dict(kind=kind, status="UNVERIFIED_LEAD", window_minutes=window_minutes,
                              references=[reference(e) for e in events], atomic_claims=claims))

    for transfer in payments:
        start, end = interval(transfer)
        sender, receiver = parties(transfer)
        related = [c for c in calls if set(parties(c)) == {sender, receiver}
                   and start - window <= interval(c)[0] and interval(c)[1] <= start]
        if related:
            call = related[-1]
            add("CALL_TO_TRANSFER", [call, transfer], [
                dict(type="CALL_BEFORE", event_id=call["event_id"], party_a=sender, party_b=receiver,
                     direction="EITHER", anchor_event_id=transfer["event_id"]), atomic_transfer(transfer)])
        onward = next((event for event in payments if parties(event)[0] == receiver
                       and parties(event)[1] not in {sender, receiver}
                       and event["provenance"]["currency"] == transfer["provenance"]["currency"]
                       and end <= interval(event)[0] and interval(event)[1] <= start + window), None)
        if onward:
            add("RAPID_ONWARD", [transfer, onward], [atomic_transfer(transfer), atomic_transfer(onward),
                dict(type="TIME_ORDER", first_event_id=transfer["event_id"], second_event_id=onward["event_id"])])

    for shared, kind in ((0, "FAN_OUT"), (1, "FAN_IN")):
        accounts = defaultdict(list)
        for event in payments:
            a, b = parties(event)
            if a != b:
                accounts[(parties(event)[shared], event["provenance"]["currency"])].append(event)
        for key in sorted(accounts):
            records = accounts[key]
            for index, first in enumerate(records):
                start, _ = interval(first)
                distinct_parties = {}
                for event in records[index:]:
                    low, high = interval(event)
                    if low >= start + window:
                        break
                    if high <= start + window:
                        distinct_parties.setdefault(parties(event)[1 - shared], event)
                    if len(distinct_parties) >= minimum_parties:
                        break
                if len(distinct_parties) >= minimum_parties:
                    members = list(distinct_parties.values())
                    add(kind, members, [atomic_transfer(e) for e in members])
                    break
    return dict(leads=leads, input_limited=limited, result_limit=MAX_LEADS)

