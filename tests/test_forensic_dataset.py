from training.forensic_dataset import build, validate


def test_forensic_training_corpus_is_partitioned_and_valid(tmp_path):
    manifest = build(tmp_path)
    assert manifest["train_count"] == 960
    assert manifest["validation_count"] == 192
    assert validate(tmp_path) == []
    assert len((tmp_path / "mlx" / "train.jsonl").read_text().splitlines()) == 960


def test_forensic_corpus_has_no_benchmark_schema_or_answer_key(tmp_path):
    build(tmp_path)
    text = (tmp_path / "train.jsonl").read_text() + (tmp_path / "valid.jsonl").read_text()
    assert "prooftrail.vdea.answer.v1" not in text
    assert '"expected_verdict"' not in text
