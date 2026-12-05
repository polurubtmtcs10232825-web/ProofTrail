"""Synthetic software fixtures only. These labels are never human review data."""
import pytest

from benchmark.answer_sets import set_score

SCOPE=dict(type="TRANSFER",sender="A",receiver="B",status="SUCCESS",currency="INR",amount_minor=125)


def answer(tx, refs):
    return dict(claim=dict(SCOPE,transaction_id=tx),record_ids=refs)


@pytest.mark.parametrize("gold,found,counts",[
    ([answer("1",["r"]),answer("2",["s"])],[answer("1",["r"])],(1,0,1)),
    ([answer("1",["r"])],[answer("1",["r"]),answer("2",["s"])],(1,1,0)),
    ([answer("1",["r"])],[answer("1",["r"])]*2,(1,0,0)),
    ([answer("1",["r"])],[],(0,0,1)),
    ([answer("1",["r"])],[answer("1",["s"])],(0,1,1)),
    ([],[],(0,0,0)),
])
def test_answer_sets(gold,found,counts):
    m=set_score(gold,found,{})
    assert (m["tp"],m["fp"],m["fn"])==counts
    assert m["exact_set"]==(counts[1:]==(0,0))
