from ai_assistant.vdea import VDEABudget, investigate


def test_feedback_changes_retrieval_and_preserves_claim():
    calls = []
    def retrieve(objective, request, acquired):
        calls.append(request)
        return [{"event_id": "e1"}] if len(calls) == 1 else [{"event_id": "e2"}]
    def verify(hypothesis, records):
        return {"status": "INSUFFICIENT", "reason": "missing role", "missing": ["counter"]} \
            if len(records) == 1 else {"status": "VERIFIED", "reason": "supported"}
    result = investigate("Was transfer T supported?", retrieve=retrieve,
        propose=lambda objective, records, hypotheses: {"claim": "T"}, verify=verify,
        feedback=lambda previous: "retrieve missing counter evidence",
        budget=VDEABudget(rounds=2, records=4, model_calls=2, graph_expansions=1,
                          verification_calls=2, seconds=10))
    assert result["final"]["hypothesis"] == {"claim": "T"}
    assert result["final"]["verification"]["status"] == "VERIFIED"
    assert calls == ["initial evidence", "retrieve missing counter evidence"]


def test_vdea_stops_when_no_progress():
    result = investigate("objective", retrieve=lambda *_: [{"event_id": "e1"}],
        propose=lambda *_: "h", verify=lambda *_: {"status": "INSUFFICIENT"},
        feedback=lambda *_: "same", budget=VDEABudget(rounds=3, records=2,
        model_calls=2, graph_expansions=1, verification_calls=2, seconds=10))
    assert result["stopping_reason"] == "no_retrieval_progress"
