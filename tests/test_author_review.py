import pytest

from benchmark.author_review import execute, read, digest_file
from benchmark.evaluate import write_json


def test_author_workflow(tmp_path, monkeypatch):
    from benchmark import author_review
    root=tmp_path/"author"
    execute("prepare",root)
    with pytest.raises(ValueError,match="manual confirmation"):
        execute("validate",root)
    path=root/"author-worksheet.json"
    rows=read(path)
    assert len(rows)==9
    # Analytic software-test fixtures only. These rows never enter the local worksheet.
    verdicts=["VERIFIED","VERIFIED","AMBIGUOUS","INSUFFICIENT","REFUTED","VERIFIED",
              "CONFLICTING","VERIFIED","INSUFFICIENT"]
    cited=[[("UPI",2),("UPI",3)],[("UPI",2)],[("UPI",2),("UPI",3)],[],[("UPI",4)],
           [("CDR",2)],[("UPI",2),("UPI",3)],[("CHAT",2),("SYSLOG",2)],[("SYSLOG",2),("SYSLOG",3)]]
    for i,(row,verdict,locs) in enumerate(zip(rows,verdicts,cited,strict=True)):
        events=read(root/"evidence"/row["case"]/"observations.json")
        refs={(e["source_type"],e["provenance"]["logical_record"]):e["event_id"] for e in events}
        selected=[refs[loc] for loc in locs]
        answers=[]
        if i==0:
            answers=[dict(claim=dict(row["scope"],transaction_id=f"library-{tx}"),record_ids=[ref])
                     for tx,ref in zip("ab",selected,strict=True)]
        elif verdict=="VERIFIED":
            answers=[dict(claim=row["scope"],record_ids=selected)]
        row.update(author="fixture author",confirmed=True,rationale="Disposable software fixture",
                   ai_assistance="NONE",expected_verdict=verdict,evidence_references=selected,expected_claims=answers)
    rows[0]["ai_assistance"]="AI_ASSISTED"
    write_json(path,rows)
    with pytest.raises(ValueError,match="record AI"):
        execute("validate",root)
    rows[0]["ai_notes"]="Fixture for disclosure validation"
    write_json(path,rows)
    identity={"endpoint":author_review.model_config.OLLAMA_URL,"model":{"digest":"fixture"}}
    monkeypatch.setattr(author_review,"model_identity",lambda:dict(identity))
    calls=[]
    def fake_generate(url,payload):
        calls.append(payload)
        return '{"proposals":[]}'
    monkeypatch.setattr(author_review,"generate",fake_generate)
    execute("freeze",root)
    frozen=digest_file(root/"freeze.json")
    assert not calls
    with pytest.raises(ValueError,match="authorization"):
        execute("evaluate",root,frozen)
    original=path.read_bytes()
    path.write_bytes(original+b"\n")
    with pytest.raises(ValueError,match="freeze mismatch"):
        execute("evaluate",root,frozen,True)
    path.write_bytes(original)
    execute("evaluate",root,frozen,True)
    execute("evaluate",root,frozen,True)
    execute("metrics",root,frozen,True)
    assert len(calls)==9
    out=root/f"results-{frozen}"
    summary=read(out/"summary.json")
    assert any(r["category"]=="MULTI" and r["mode"]=="COMBINED" and r["tp"]==2 for r in summary)
    assert all(r["evaluation"]==author_review.LABEL for r in summary)
    by_mode=read(out/"by-mode.json")
    assert by_mode[0]["verified_finding_coverage"]==0
    assert by_mode[1]["explicit_accuracy"]==1
    revised=dict(identity["model"],digest="changed")
    monkeypatch.setattr(author_review,"model_identity",lambda:dict(identity,model=revised))
    with pytest.raises(ValueError,match="freeze mismatch"):
        execute("metrics",root,frozen,True)
    monkeypatch.setattr(author_review,"model_identity",lambda:dict(identity))
    bundle=next(out.glob("*.ptbundle"))
    bundle.write_bytes(b"{}")
    with pytest.raises(ValueError):
        execute("metrics",root,frozen,True)
