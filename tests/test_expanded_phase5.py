import json

import pytest

from benchmark.phase5.expanded import examples, parse_response, validate_pair
from benchmark.phase5.teacher_scale import assess, request_body


def test_expansion_has_unique_training_prompts_and_disjoint_cases():
    a,b = (list(examples(split)) for split in ("train","validation"))
    assert len(a)==len({x["prompt"] for x in a})==960
    assert len(b)==120
    assert not {x["case_id"] for x in a} & {x["case_id"] for x in b}
    assert all(parse_response(x["response"],x)==json.loads(x["response"]) for x in a+b)
    with pytest.raises(ValueError):
        list(examples("final"))


def test_teacher_acceptance_checks_independent_truth():
    row=next(examples("train"))
    body=request_body(row)
    assert "answer" not in json.loads(body["messages"][0]["content"].split("\n",1)[1])
    choice={"finish_reason":"stop", "message":{"content":json.dumps(
        dict(variant=2,answer=json.loads(row["response"])))}}
    result=dict(model="deepseek-flash",choices=[choice])
    assert assess(row,result)["prompt"]==row["variants"][2]
    choice["message"]["content"]='{"variant":2,"answer":{"claims":[]}}'
    with pytest.raises(ValueError, match="scope"):
        assess(row,result)
    with pytest.raises(ValueError, match="sufficient"):
        validate_pair([row],[row],80)


def test_budget_accounts_for_preserved_pilot(monkeypatch):
    from benchmark.phase5 import teacher_scale
    monkeypatch.setattr(teacher_scale,"pilot_count",lambda: 20)
    assert teacher_scale.plan(510)==0.795
    with pytest.raises(ValueError):
        teacher_scale.plan(511)
