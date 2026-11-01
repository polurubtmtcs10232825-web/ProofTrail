
from pathlib import Path
from ingestors.event_store import get_events


def _normalise(value):
    return str(value or "").strip().casefold()


def _result(status, message, matches=None, warnings=None):
    matches = matches or []

    return {
        "status": status,
        "message": message,
        "supporting_events": [
            {
                "event_id": event["event_id"],
                "evidence_id": event["source_evidence_id"],
                "source": event["source_type"],
                "time_utc": event["event_time_utc"],
            }
            for event in matches
        ],
        "warnings": warnings or [],
    }


def verify_transfer(db_path: Path, case_id: str,
                    sender: str, receiver: str, amount: float):
    """Check for an exact matching UPI transfer."""

    events = get_events(db_path, case_id)

    matches = [
        event for event in events
        if event["event_type"] == "TRANSFER"
        and _normalise(event["actor"]) == _normalise(sender)
        and _normalise(event["target"]) == _normalise(receiver)
        and event["amount"] is not None
        and abs(float(event["amount"]) - float(amount)) < 0.001
    ]

    if matches:
        warnings = []

        if len(matches) > 1:
            warnings.append(
                "Multiple matching records found. "
                "Check whether these are duplicate imports."
            )

        return _result(
            "VERIFIED",
            "A matching transfer record was found.",
            matches,
            warnings,
        )

    return _result(
        "INSUFFICIENT",
        "No exact matching transfer record was found. "
        "This does not prove that the transfer did not happen."
    )


def verify_call(db_path: Path, case_id: str,
                party_a: str, party_b: str):
    """Check whether a call record exists between two parties."""

    events = get_events(db_path, case_id)

    matches = [
        event for event in events
        if event["event_type"] == "CALL"
        and (
            (
                _normalise(event["actor"]) == _normalise(party_a)
                and _normalise(event["target"]) == _normalise(party_b)
            )
            or
            (
                _normalise(event["actor"]) == _normalise(party_b)
                and _normalise(event["target"]) == _normalise(party_a)
            )
        )
    ]

    if matches:
        warnings = []

        if len(matches) > 1:
            warnings.append(
                "Multiple matching call records found. "
                "Some may be duplicate imports."
            )

        return _result(
            "VERIFIED",
            "A call record between the two parties was found.",
            matches,
            warnings,
        )

    return _result(
        "INSUFFICIENT",
        "No matching call record was found. "
        "Absence of a record does not prove no call occurred."
    )


def verify_event_order(db_path: Path, case_id: str,
                       first_event_id: str,
                       second_event_id: str):
    """Check whether the first event occurred before the second."""

    events = get_events(db_path, case_id)

    first = next(
        (e for e in events if e["event_id"] == first_event_id),
        None,
    )

    second = next(
        (e for e in events if e["event_id"] == second_event_id),
        None,
    )

    if first is None or second is None:
        return _result(
            "INSUFFICIENT",
            "One or both event IDs could not be found."
        )

    matches = [first, second]

    if first["event_time_utc"] < second["event_time_utc"]:
        return _result(
            "VERIFIED",
            "The first event occurred before the second event.",
            matches,
        )

    if first["event_time_utc"] > second["event_time_utc"]:
        return _result(
            "REFUTED",
            "The recorded timestamps show the first event occurred "
            "after the second event.",
            matches,
        )

    return _result(
        "INSUFFICIENT",
        "Both events have the same timestamp. "
        "Their relative order cannot be established.",
        matches,
    )
