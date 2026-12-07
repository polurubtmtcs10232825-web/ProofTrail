"""Deterministic, source-bound evidence profiling."""
from collections import Counter
from datetime import datetime


def profile(events, *, rejected=(), source_inventory=()):
    rows = list(events); timestamps = [r.get("event_time_utc") or r.get("timestamp") for r in rows]
    timestamps = [t for t in timestamps if t]
    sources = Counter(r.get("source_type", r.get("source", "UNKNOWN")) for r in rows)
    entities = Counter(x for r in rows for x in (r.get("actor"), r.get("target")) if x)
    relationships = Counter((r.get("actor"), r.get("target")) for r in rows
                            if r.get("actor") and r.get("target"))
    fields = Counter(k for r in rows for k in r.keys())
    network = [r for r in rows if r.get("source_type") == "ZEEK_CONN"]
    network_fields = [__import__("json").loads(r.get("details_json") or "{}") for r in network]
    network_stats = {
        "unique_source_ips": len({r.get("actor") for r in network if r.get("actor")}),
        "unique_destination_ips": len({r.get("target") for r in network if r.get("target")}),
        "protocols": dict(Counter(r.get("proto") for r in network_fields if r.get("proto"))),
        "destination_ports": dict(Counter(r.get("id.resp_p") for r in network_fields if r.get("id.resp_p") is not None)),
        "connection_states": dict(Counter(r.get("conn_state") for r in network_fields if r.get("conn_state"))),
        "traffic_bytes": {"orig": sum(r.get("orig_bytes", 0) or 0 for r in network_fields if isinstance(r.get("orig_bytes", 0), int)),
                          "resp": sum(r.get("resp_bytes", 0) or 0 for r in network_fields if isinstance(r.get("resp_bytes", 0), int))},
        "frequent_endpoints": {str(k): v for k, v in Counter((r.get("actor"), r.get("target")) for r in network if r.get("actor") and r.get("target")).most_common(20)},
    } if network else {}
    return {"source_count": len(source_inventory) if source_inventory else len(sources),
            "record_count": len(rows), "parsed_records": len(rows),
            "rejected_records": len(list(rejected)),
            "missing_required_fields": sorted(k for k in ("event_id", "source_type") if not all(r.get(k) for r in rows)),
            "duplicate_observations": len(rows) - len({r.get("event_id") for r in rows}),
            "source_types": dict(sources), "timestamp_range": [min(timestamps), max(timestamps)] if timestamps else [],
            "timestamp_precision": Counter((r.get("provenance") or {}).get("timestamp_precision", "unavailable") for r in rows),
            "event_distributions": dict(Counter(r.get("event_type", "unavailable") for r in rows)),
            "supported_entities": dict(entities), "recorded_relationships": {str(k): v for k,v in relationships.items()},
            "activity_frequency": dict(Counter(r.get("actor", "unavailable") for r in rows)),
            "available_fields": dict(fields), "network": network_stats,
            "data_quality_limitations": [] if rows else ["No parsed evidence records"]}
