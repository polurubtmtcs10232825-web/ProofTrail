import json

from benchmark.vdea_bench import generate, score, validate, write_pilot


def test_pilot_is_reproducible_and_valid(tmp_path):
    cases1, answers1 = generate(7)
    cases2, answers2 = generate(7)
    assert cases1 == cases2 and answers1 == answers2
    assert validate(cases1, answers1) == []
    manifest = write_pilot(tmp_path, 7)
    assert manifest["case_count"] == 64
    assert len((tmp_path / "cases.jsonl").read_text().splitlines()) == 64
    assert len((tmp_path / "answer_keys.jsonl").read_text().splitlines()) == 64


def test_score_handles_alternative_support_and_empty_output():
    cases, answers = generate()
    by_id = {a["case_id"]: a for a in answers}
    predictions = [{"case_id": a["case_id"], "verdict": a["expected_verdict"],
                   "supporting_refs": a["supporting_refs"]} for a in answers]
    result = score(predictions, by_id)
    assert result["structured_validity"] == 1.0
    assert result["claim_resolution"] == 1.0
    assert result["support_f1"] == 1.0


def test_keyword_baseline_resolution_is_a_trivial_default_not_reasoning():
    cases, answers = generate()
    result = score(__import__("benchmark.vdea_bench", fromlist=["keyword_baseline"]).keyword_baseline(cases),
                   {a["case_id"]: a for a in answers})
    assert result["claim_resolution"] == 0.25
    assert result["claim_resolution"] == sum(a["expected_verdict"] == "INSUFFICIENT" for a in answers) / len(answers)


def test_score_reports_missing_malformed_and_timeout_rows():
    _, answers = generate()
    by_id = {a["case_id"]: a for a in answers}
    row = {"case_id": answers[0]["case_id"], "verdict": "VERIFIED", "supporting_refs": [], "timeout": True}
    result = score([row], by_id)
    assert result["timeouts"] == 1 and result["missing_predictions"] == 63
    assert result["malformed_outputs"] == 0


def test_answer_keys_do_not_occur_in_case_records(tmp_path):
    write_pilot(tmp_path)
    case_text = (tmp_path / "cases.jsonl").read_text()
    assert '"expected_verdict"' not in case_text
    assert '"supporting_refs"' not in case_text
