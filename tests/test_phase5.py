import pytest

from ai_assistant.compact import decode
from benchmark.phase5.v2 import FAMILIES, examples, rank, scenario


def test_family_isolation_and_generation():
    assert len(set().union(*FAMILIES.values()))==sum(map(len,FAMILIES.values()))
    assert next(examples("train"))!=next(examples("validation"))
    with pytest.raises(ValueError, match="public"):
        scenario("final",0)


def test_ranking_is_stable_and_case_bound():
    case,rows,_,tasks=scenario("validation",0)
    q,relevant,_=tasks[3]
    context=rank(case,rows,q,True,4)
    assert set(relevant)<={r["ref"] for r in context}
    assert rank(case,rows[::-1],q,True,4)==context
    with pytest.raises(ValueError):
        rank("wrong",rows,q,True)


@pytest.mark.parametrize("raw",['{"refs":','{"refs":["bogus"]}','{"refs":[],"refs":[]}','{"refs":["r0","r0"]}'])
def test_no_repair_of_invalid_selection(raw):
    _,rows,_,_=scenario("train",0)
    with pytest.raises(ValueError):
        decode(raw,rows)

def test_empty_snapshot_does_not_contact_model():
    from ai_assistant.compact import propose_transfers

    assert propose_transfers({"snapshot":[],"case_id":"empty"},"Find transfers",
                             transport=lambda *_: pytest.fail("unexpected inference"))==[]

def test_teacher_dry_run_and_resume(tmp_path,monkeypatch):
    import json
    import sqlite3
    import sys
    from benchmark.phase5 import teacher

    monkeypatch.setattr(teacher,"ROOT",tmp_path)
    monkeypatch.setattr(sys,"argv",["teacher"])
    monkeypatch.delenv("DEEPSEEK_API_KEY",raising=False)
    teacher.main()
    assert list(tmp_path.iterdir())==[]
    calls=[]
    class Connection:
        def __init__(self,host,timeout):
            assert host=="api.deepseek.com"
        def request(self,method,path,body,headers):
            calls.append(json.loads(body))
        def getresponse(self):
            self.status=200
            return self
        def read(self,limit):
            return json.dumps(dict(model="deepseek-flash",usage=dict(prompt_tokens=10,completion_tokens=5),
                choices=[dict(finish_reason="stop",message=dict(content='{"refs":[]}'))])).encode()
        def close(self):
            pass
    monkeypatch.setattr(teacher.http.client,"HTTPSConnection",Connection)
    monkeypatch.setenv("DEEPSEEK_API_KEY","synthetic-test-key")
    monkeypatch.setattr(sys,"argv",["teacher","--approved-pilot"])
    teacher.main()
    teacher.main()
    assert len(calls)==20
    with sqlite3.connect(tmp_path/"teacher.sqlite") as db:
        assert db.execute("SELECT count(*) FROM calls WHERE reason='accepted'").fetchone()[0] in range(1,20)
    assert all("response" not in json.loads(call["messages"][0]["content"].split("\n",1)[1]) for call in calls)
