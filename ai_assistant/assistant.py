
import sqlite3
import re
import math
from pathlib import Path

DATABASE = Path(__file__).resolve().parent.parent / "events.sqlite3"


def tokenize(text):
    return set(
        re.findall(r"[a-zA-Z0-9@._+-]+", str(text).lower())
    )


def retrieve_events(question, case_id="CASE-001", limit=10):

    conn = sqlite3.connect(str(DATABASE))
    conn.row_factory = sqlite3.Row

    try:
        rows = conn.execute(
            """
            SELECT event_id, case_id, source_type,
                   source_filename, source_row,
                   event_time_utc, original_timestamp,
                   event_type, actor, target, amount,
                   message, details_json
            FROM events
            WHERE case_id = ?
            ORDER BY event_time_utc
            """,
            (case_id,)
        ).fetchall()
    finally:
        conn.close()

    query_terms = tokenize(question)

    if not query_terms:
        return []

    amount_match = re.search(
        r"(?:₹|rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)",
        question.lower()
    )

    requested_amount = None

    if amount_match:
        requested_amount = float(
            amount_match.group(1).replace(",", "")
        )

    ranked_events = []

    for row in rows:
        event = dict(row)

        # Exact amount filtering
        if requested_amount is not None:
            if event["amount"] is None:
                continue

            if float(event["amount"]) != requested_amount:
                continue

        searchable_text = " ".join(
            str(event.get(field) or "")
            for field in [
                "source_type",
                "event_type",
                "actor",
                "target",
                "amount",
                "message",
                "details_json",
                "source_filename"
            ]
        )

        event_terms = tokenize(searchable_text)
        matching_terms = query_terms.intersection(event_terms)

        if not matching_terms:
            continue

        score = len(matching_terms) / math.sqrt(
            max(len(event_terms), 1)
        )

        important_text = tokenize(
            str(event.get("message") or "") + " " +
            str(event.get("event_type") or "")
        )

        score += 0.5 * len(
            query_terms.intersection(important_text)
        )

        event["relevance_score"] = round(score, 4)
        ranked_events.append(event)

    ranked_events.sort(
        key=lambda event: event["relevance_score"],
        reverse=True
    )

    return ranked_events[:limit]


def investigate(question, case_id="CASE-001", limit=10):

    events = retrieve_events(question, case_id, limit)

    if not events:
        return {
            "case_id": case_id,
            "question": question,
            "status": "INSUFFICIENT_EVIDENCE",
            "message": "No matching events were found in this case.",
            "supporting_event_ids": [],
            "events": []
        }

    event_ids = [
        event["event_id"] for event in events
    ]

    return {
        "case_id": case_id,
        "question": question,
        "status": "MATCHES_FOUND",
        "message": (
            f"Found {len(events)} potentially relevant records. "
            "Review the evidence before drawing conclusions."
        ),
        "supporting_event_ids": event_ids,
        "events": events
    }
