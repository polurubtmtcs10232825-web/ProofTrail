import json
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ai_assistant.gated import capture
from ai_assistant.research_claims import verify_proposals
from benchmark.phase5.balanced import exposure_indices, local_cases, verification_examples
from benchmark.phase5.expanded import parse_response
from case_registry import create_case
from vault.registration import Foundation


def test_balanced_exposure_has_one_pass_and_seeded_partial_second():
    result = exposure_indices(288,54)
    assert len(result)==432
    assert result[:288]==list(range(288))
    assert len(set(result[288:]))==144
    assert exposure_indices(288,54)==result
    with pytest.raises(ValueError):
        exposure_indices(288,35)


def test_development_partition_and_verification_intent():
    dev=list(local_cases("confirmation"))
    probes=list(verification_examples())
    assert len(dev)==72 and len({r["case_id"] for r in dev[6:]})==22
    assert not {r["case_id"] for r in dev[:6]} & {r["case_id"] for r in dev[6:]}
    assert not {r["case_id"] for r in dev} & {r["case_id"] for r in probes}
    assert len(probes)==36
    for row in probes:
        assert parse_response(row["response"],row)["claims"]
    with pytest.raises(ValueError):
        parse_response('```json\n'+dev[0]["response"]+'\n```',dev[0])


def test_explicit_failed_transfer_is_preserved_as_refuted_proposal(tmp_path):
    db=Foundation(tmp_path/"meta",tmp_path/"vault",tmp_path/"ledger",tmp_path/"event")
    case=create_case(db.db,"synthetic confirmation")
    key=Ed25519PrivateKey.generate()
    content=(b"timestamp,sender,receiver,amount,status,transaction_id\n"
             b"2026-02-01T12:00:00Z,a,b,1.25,FAILED,t1\n")
    eid=db.register(case,"upi.csv",content,"Synthetic","",lambda:key,str(uuid.uuid4()))
    db.ingest(case,eid,"UPI")
    snapshot=capture(db,case)
    event=snapshot["snapshot"][0]
    raw='{"claims":[["TRANSFER","e42"]]}'
    packet={"prompt":"contract\n"+json.dumps({"evidence":[{"ref":"e42","source":"UPI"}]})}
    result=verify_proposals(snapshot,raw,packet,{"e42":event["event_id"]})
    assert result[0]["claim"]["amount_minor"]==125
    assert result[0]["decision"]["status"]=="REFUTED"
    with pytest.raises(ValueError,match="outside"):
        verify_proposals(snapshot,raw,packet,{"e42":"0"*64})

def test_constrained_grammar_uses_packet_only_and_allows_abstention():
    from training.constraint import constraint

    class Tokenizer:
        eos_token_id=0
        def encode(self,text,add_special_tokens=False):
            return list(text.encode())
    class Prefix(list):
        def __getitem__(self,k):
            value=super().__getitem__(k)
            return Prefix(value) if isinstance(k,slice) else value
        def tolist(self):
            return list(self)
    packet={"evidence":[{"ref":"a","source":"CDR"},{"ref":"b","source":"UPI"}]}
    allowed=constraint(Tokenizer(),1,{"prompt":"question\n"+json.dumps(packet)})
    for answer in ([],[["TRANSFER","b"]],[["CALL_BEFORE","a","b"]],[["TIME_ORDER","b","a"]]):
        prefix=Prefix([999])
        for byte in json.dumps({"claims":answer},separators=(",",":")).encode():
            assert byte in allowed(0,prefix)
            prefix.append(byte)
        assert allowed(0,prefix)==[0]
    prefix=Prefix([999,*b'{"claims":[["TRANSFER","'])
    assert allowed(0,prefix)==[ord("b")]
