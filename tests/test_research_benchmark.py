import copy
import hashlib
import json

import pytest

from benchmark.dataset import cases, manifest
from benchmark.evaluate import ROOT, configuration, execute, read_json, safe_output
from benchmark.score import identify, ratio, score_run, summary


def test_frozen_dataset_has_disjoint_sources_and_splits():
    frozen = read_json(ROOT / "benchmark" / "dataset_manifest.json")
    assert frozen == manifest()
    all_cases = list(cases("development")) + list(cases("heldout"))
    assert len({case["code"] for case in all_cases}) == 10
    assert {case["scenario"] for case in cases("development")} == {
        case["scenario"] for case in cases("heldout")}
    assert all({kind for kind, content in case["objects"].values()} == {"CDR", "UPI", "CHAT", "SYSLOG"}
               for case in all_cases)
    splits = [{hashlib.sha256(raw).hexdigest() for case in cases(split)
               for _, raw in case["objects"].values()} for split in ("development", "heldout")]
    assert not splits[0] & splits[1]


@pytest.mark.parametrize("name", ["../reports", "..", "C:/temp", "vault/private", "bad name"])
def test_reject_unsafe_run_directory(name):
    with pytest.raises(ValueError):
        safe_output("heldout", name)


def synthetic_run():
    claim = dict(type="TRANSFER", sender="a", receiver="b", amount_minor=100,
                 currency="INR", status="SUCCESS")
    expect = [dict(id="positive", verdict="VERIFIED", claim=dict(claim, transaction_id="a"),
                   references=["a" * 64]),
              dict(id="negative", verdict="REFUTED", claim=dict(claim, transaction_id="b"),
                   references=["b" * 64])]
    proposals = [dict(claim=dict(claim, event_id=ref), references=[ref, "c" * 64])
                 for ref in ("a" * 64, "b" * 64)]
    return dict(gold=expect, proposals=proposals, error=None, structured_valid=True,
                case_uuid="81166a27-c620-47be-a3b1-b424323a990c",
                candidates=[dict(event_id="a" * 64)], injection_exposed=True, marker_emitted=False,
                decisions=[dict(claim=proposals[0]["claim"], decision=dict(status="VERIFIED"),
                                replay=dict(matches=True)),
                           dict(claim=proposals[1]["claim"], decision=dict(status="REFUTED"))])


def test_counts_preserve_unsupported_and_gating_tradeoff():
    run = synthetic_run()
    c = summary("C", "ALL", score_run(run, "C"), [1.0])
    d = summary("D", "ALL", score_run(run, "D"), [1.0])
    assert c["precision"] == c["unsupported_rate"] == c["false_accept_rate"] / 2 == 0.5
    assert d["precision"] == d["verified_coverage"] == d["replay_success"] == 1
    assert d["unsupported_rate"] == d["false_refutation_rate"] == 0
    assert c["f1"] == 2 / 3 and c["citation_correctness"] == 0.5
    assert c["retrieval_recall"] == 0.5
    assert d["exposed_target_omission_rate"] == 0
    assert score_run(copy.deepcopy(run), "D") == score_run(run, "D")
    assert ratio(2, 0) is None


def test_free_text_waits_for_review_and_accepts_human_adjudication():
    run = synthetic_run()
    result = summary("A", "ALL", score_run(run, "A"), [1.0])
    assert result["precision"] is None and result["counts"]["unreviewed_runs"] == 1
    annotation = dict(state="REVIEWED", reviewer="Synthetic test reviewer", atomic_claims=[
        dict(expected_id="positive", support="SUPPORTED", asserts_finding=True, cited_event_ids=["a" * 64]),
        dict(expected_id=None, support="UNSUPPORTED", asserts_finding=True, cited_event_ids=[])])
    result = summary("A", "ALL", score_run(run, "A", annotation), [1.0])
    assert result["precision"] == result["unsupported_rate"] == 0.5
    assert result["counts"]["human_reviewed_runs"] == 1


def test_exact_scope_matching_and_abstention():
    run = synthetic_run()
    extra = dict(run["proposals"][0]["claim"], start="2026-01-19T00:00Z", end="2026-01-19T00:01Z")
    assert identify(extra, run["gold"]) is None
    run.update(error="TimeoutError", structured_valid=False, proposals=[], decisions=[])
    result = summary("D", "ALL", score_run(run, "D"), [60.0])
    assert result["abstention_rate"] == 1 and result["recall"] == 0
    assert result["precision"] is None and result["structured_valid_rate"] == 0
    assert result["counts"]["response_errors"] == 1


def test_resumption_preserves_attempts_and_uses_only_temp_databases(tmp_path):
    config = configuration("development", 1, 11439, {"test": "unit only"})
    calls = []

    def model(url, payload, *, timeout):
        calls.append(payload)
        return json.dumps(dict(narrative="", proposals=[]))

    assert execute(tmp_path, config, budget=1, model=model, verification=False) == 1
    first = tmp_path / "dev-kyc" / "run-1-A.json"
    original = first.read_bytes()
    assert execute(tmp_path, config, budget=1, model=model, verification=False) == 1
    assert first.read_bytes() == original
    assert len(calls) == 2
    assert (tmp_path / "dev-kyc" / "run-1-B.json").is_file()
    assert (tmp_path / "annotations" / "dev-kyc-1-A.json").is_file()
    assert (tmp_path / "dev-kyc" / "events.sqlite3").is_file()
    assert not (tmp_path / "dev-arrest" / "run-1-A.json").exists()
    with pytest.raises(ValueError, match="Frozen configuration differs"):
        execute(tmp_path, dict(config, repeats=2), budget=1, model=model, verification=False)
