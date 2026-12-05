from itertools import product
import json

import pytest
from benchmark.graph_dev import fixture
from benchmark.graphbench_security import controls
from reports.compositional import graph


def test_all_reachable_binary_conjunction_verdicts(tmp_path):
    s,ids,_=fixture(tmp_path)
    rows=s["snapshot"]
    e=next(e for e in rows if e["event_id"]==ids[-1])
    conflict=dict(e,event_id="c"*64,provenance=dict(e["provenance"],amount_minor=201))
    first=next(e for e in rows if e["event_id"]==ids[1])
    other_details=json.loads(first["details_json"])
    other_details["transaction_id"]="distinct-first"
    distinct=dict(first,event_id="d"*64,details_json=json.dumps(other_details))
    rows=rows+[conflict,distinct]
    def before(x,y):
        return dict(type="TIME_ORDER",first_event_id=x,second_event_id=y)
    choices={
        "INVALID":before(ids[0],"bad"),
        "UNSUPPORTED_TYPE":{"type":"UNKNOWN"},
        "CONFLICTING":before(ids[0],ids[-1]),
        "REFUTED":before(ids[1],ids[0]),
        "AMBIGUOUS":dict(type="TRANSFER",sender="a",receiver="b",amount_minor=200,currency="INR",status="SUCCESS"),
        "INSUFFICIENT":before(ids[0],"1"*64),
        "VERIFIED":before(ids[0],ids[1]),
    }
    ranks={k:i for i,k in enumerate(choices)}
    for a,b in product(choices,repeat=2):
        children=[choices[a],choices[b]]
        g=graph(s["case_id"],dict(type="COMPOSITE_CLAIM",children=children),rows)
        root=g["nodes"][g["root"]]
        assert root["status"]==min((a,b),key=ranks.get)
        assert {g["nodes"][x]["status"] for x in root["dependencies"]}=={a,b}
        swapped=graph(s["case_id"],dict(type="COMPOSITE_CLAIM",children=children[::-1]+children),rows)
        assert swapped==g
    nested=dict(type="COMPOSITE_CLAIM",children=[dict(type="COMPOSITE_CLAIM",children=[choices["VERIFIED"]]),choices["REFUTED"]])
    g=graph(s["case_id"],nested,rows)
    assert g["nodes"][g["root"]]["status"]=="REFUTED"
    with pytest.raises(ValueError,match="case inventory"):
        graph(s["case_id"],nested,[dict(rows[0],case_id="foreign"),*rows[1:]])


def test_independent_enumerated_interval_oracle(tmp_path):
    s,ids,_=fixture(tmp_path)
    # Enumerate possible instants on a microsecond grid independently of bounds/order.
    for shift,width_a,width_b,limit in product((-1,0,1,999,1000,1001),(1,10),(1,10),(0,1)):
        left=list(range(10000,10000+width_a))
        right=list(range(10000+shift,10000+shift+width_b))
        comparisons=[x<y for x in left for y in right]
        distances=[abs(x-y)<=limit*1000 for x in left for y in right]
        events=[]
        for eid,start,width in zip(ids,[left[0],right[0]],[width_a,width_b]):
            event=next(e for e in s["snapshot"] if e["event_id"]==eid)
            events.append(dict(event,event_time_utc=f"2026-01-01T08:00:00.{start:06d}Z",
                               provenance=dict(event["provenance"],timestamp_precision="fraction-6" if width==1 else "fraction-5")))
        cases=[
            (dict(type="EVENT_SEQUENCE",event_ids=ids[:2]),
             "VERIFIED" if all(comparisons) else "REFUTED" if max(right)<min(left) else "INSUFFICIENT"),
            (dict(type="TEMPORAL_CORRELATION",event_ids=ids[:2],within_ms=limit),
             "VERIFIED" if all(distances) else "REFUTED" if not any(distances) else "INSUFFICIENT"),
        ]
        for claim,expected in cases:
            g=graph(s["case_id"],claim,events)
            assert g["nodes"][g["root"]]["status"]==expected


def test_adversarial_controls(tmp_path):
    rows=controls(tmp_path)
    assert len(rows)==23 and sum(r["accepted"] for r in rows)==2
