from ai_assistant.profiling import profile
from ai_assistant.providers import GenerationBudget, ModelIdentity, ProviderResult, comparison_record, parse_json_output


def test_provider_envelope_keeps_identity_and_raw_output():
    result = comparison_record([ProviderResult({"provider": "test", "model": "x"},
                                                '{"status":"ok"}', .1, True, "stop")])
    assert result["models"][0]["raw_output"] == '{"status":"ok"}'
    assert result["models"][0]["model"] == "x"


def test_profile_does_not_invent_missing_fields():
    rows = [{"event_id": "e1", "source_type": "UPI", "event_type": "TRANSFER",
             "event_time_utc": "2025-01-01T00:00:00Z", "actor": "a", "target": "b"}]
    result = profile(rows)
    assert result["record_count"] == 1
    assert result["timestamp_range"] == ["2025-01-01T00:00:00Z", "2025-01-01T00:00:00Z"]
    assert "amount" not in result["available_fields"]


def test_json_parser_only_normalizes_markdown_fence():
    value, mode = parse_json_output('```json\n{"status":"ok"}\n```')
    assert value == {"status": "ok"}
    assert mode == "fenced_json"
