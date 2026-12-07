"""Examiner-controlled model comparison and finding selection."""
from hashlib import sha256
import json


def immutable_snapshot(snapshot):
    payload = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), default=str).encode()
    return {"snapshot": snapshot, "snapshot_sha256": sha256(payload).hexdigest()}


def compare(objective, snapshot, analyses):
    frozen = immutable_snapshot(snapshot)
    return {"objective": objective, "snapshot_sha256": frozen["snapshot_sha256"],
            "analyses": list(analyses), "independent": True,
            "agreement": _agreement(analyses)}


def _agreement(analyses):
    claims = []
    for analysis in analyses:
        claims.append({json.dumps(c.get("claim", c), sort_keys=True, default=str): c
                       for c in analysis.get("claims", [])})
    if len(claims) < 2:
        return {"agreed": [], "disputed": []}
    keys = set(claims[0]) | set(claims[1])
    return {"agreed": sorted(k for k in keys if k in claims[0] and k in claims[1]),
            "disputed": sorted(k for k in keys if (k in claims[0]) != (k in claims[1]))}


def select(comparison, selections, note=""):
    """Select reviewed findings without changing their verification status."""
    chosen = []
    for item in selections:
        model = item.get("model")
        index = item.get("index")
        source = next((a for a in comparison["analyses"] if a.get("model") == model), None)
        if source is None or type(index) is not int or not 0 <= index < len(source.get("claims", [])):
            raise ValueError("Selection does not match preserved model analysis")
        finding = dict(source["claims"][index])
        finding["selected_from_model"] = model
        chosen.append(finding)
    return {"objective": comparison["objective"], "snapshot_sha256": comparison["snapshot_sha256"],
            "selected": chosen, "examiner_note": str(note)[:2000]}
