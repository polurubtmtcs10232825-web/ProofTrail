"""Bounded Verifier-Directed Evidence Acquisition (VDEA)."""
from dataclasses import dataclass
from time import monotonic


@dataclass(frozen=True)
class VDEABudget:
    rounds: int = 3
    records: int = 36
    model_calls: int = 6
    graph_expansions: int = 3
    verification_calls: int = 12
    seconds: int = 60

    def __post_init__(self):
        if any(type(v) is not int or v < 1 for v in self.__dict__.values()):
            raise ValueError("VDEA budgets must be positive integers")


def investigate(objective, *, retrieve, propose, verify, feedback, budget=VDEABudget(),
                initial_hypotheses=(), snapshot_id=""):
    """Run retrieval -> proposition -> verification -> directed retrieval.

    ``retrieve`` receives (objective, request, acquired_records); ``propose``
    receives the objective and current records.  ``verify`` must return a
    machine-readable result with status/reason.  ``feedback`` converts that
    result into a retrieval request.  The original objective and proposition
    are retained in every trace row.
    """
    started = monotonic(); records = []; trace = []; seen = set(); requests_seen = set(); verification_cache = {}; hypotheses = list(initial_hypotheses)
    final = None; stopping = "budget_exhausted"
    for round_no in range(1, budget.rounds + 1):
        if monotonic() - started >= budget.seconds:
            stopping = "wall_clock_budget"; break
        request = "initial evidence" if round_no == 1 else feedback(final)
        request_key = repr(request)
        if request_key in requests_seen:
            stopping = "repeated_retrieval_request"; break
        requests_seen.add(request_key)
        found = retrieve(objective, request, tuple(records))
        added = 0
        for record in found:
            key = record.get("event_id") or record.get("id") or repr(record)
            if key not in seen and len(records) < budget.records:
                seen.add(key); records.append(record); added += 1
        trace.append({"round": round_no, "action": "retrieve", "objective": objective,
                      "request": request, "records": list(seen), "added": added})
        if not records:
            stopping = "no_admissible_evidence"; break
        proposal = propose(objective, tuple(records), tuple(hypotheses))
        if proposal is None:
            stopping = "unsupported_verification_scope"; break
        if proposal not in hypotheses:
            hypotheses.append(proposal)
        verification_key = (repr(proposal), tuple(sorted(seen)))
        result = verification_cache.get(verification_key)
        if result is None:
            result = verify(proposal, tuple(records)); verification_cache[verification_key] = result
        final = {"hypothesis": proposal, "verification": result}
        trace.append({"round": round_no, "action": "verify", "objective": objective,
                      "hypothesis": proposal, "verification": result,
                      "missing": result.get("missing", []),
                      "contradictory": result.get("contradictory", [])})
        if result.get("status") in {"VERIFIED", "REFUTED"}:
            stopping = "terminal_verification"; break
        if added == 0:
            stopping = "no_retrieval_progress"; break
    return {"objective": objective, "snapshot_id": snapshot_id, "hypotheses": hypotheses,
            "records": records, "final": final, "trace": trace,
            "stopping_reason": stopping, "elapsed_seconds": round(monotonic()-started, 3),
            "budget": budget.__dict__}
