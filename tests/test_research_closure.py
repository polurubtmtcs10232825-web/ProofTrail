import json
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ai_assistant.gated import capture
from case_registry import create_case
from reports.bound_proof import export_bundle
from reports.compositional import assemble,replay
from vault.registration import Foundation


def replay_here(path,key,sha):
    return replay(path,trusted_key=key,expected_digest=sha)


def test_temporal_native_locators_versioned(tmp_path):
    f=Foundation(tmp_path/"meta",tmp_path/"vault",tmp_path/"chain",tmp_path/"events")
    key=Ed25519PrivateKey.generate()
    case=create_case(f.db,"synthetic locator regression")
    raw=b'{"timestamp":"2026-01-01T00:00:00Z","event_type":"E","message":"first"}\n{"timestamp":"2026-01-01T00:00:01Z","event_type":"E","message":"second"}\n'
    op=f.register(case,"input.jsonl",raw,"engineering","",lambda:key,str(uuid.uuid4()))
    assert f.ingest(case,op,"JSONL")==2
    snap=capture(f,case)
    claim=dict(type="TEMPORAL_CORRELATION",event_ids=[e["event_id"] for e in snap["snapshot"]],within_ms=2000)
    pub=key.public_key().public_bytes_raw()
    for version in (1,2,3):
        bundle=assemble(case,claim,snap["sources"],0,schema=f"prooftrail.graph.v{version}")
        path=tmp_path/f"v{version}"
        h=export_bundle(path,bundle,key)
        graph=replay_here(path,pub,h)
        refs=[r["reference"] for r in graph["nodes"][graph["root"]]["records"]]
        if version==3:
            assert {ref["locator"]["byte_start"] for ref in refs}=={0,len(raw.splitlines(keepends=True)[0])}
            for ref in refs:
                span=ref["locator"]
                assert json.loads(raw[span["byte_start"]:span["byte_end"]])["message"] in ("first","second")
        else:
            assert all("locator" not in r for r in refs)
    ref=bundle["graph"]["nodes"][bundle["graph"]["root"]]["records"][0]["reference"]
    ref["locator"]["byte_end"]+=1
    bad=tmp_path/"mutated"
    h=export_bundle(bad,bundle,key)
    with pytest.raises(ValueError,match="Reconstructed graph differs"):
        replay_here(bad,pub,h)
