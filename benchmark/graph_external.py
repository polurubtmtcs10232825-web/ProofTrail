"""Local-only check of the pinned Windows source member. Never execute event messages."""
from pathlib import Path
import json
import subprocess
import sys
import uuid
from tempfile import TemporaryDirectory

from ai_assistant.gated import capture
from case_registry import create_case
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from reports.bound_proof import digest,export_bundle
from reports.compositional import manifest
from vault.registration import Foundation


def main():
    source=Path("benchmark_runs/graph6b-external/psh_windows_vault_web_credentials_2020-10-2819191483.json")
    raw=source.read_bytes()
    if digest(raw)!="95f0a18248da7f1be5f81012dfb8a43ef521d10da6624ed85d177cb7ec068002":
        raise ValueError("Unexpected archive member bytes")
    with TemporaryDirectory(ignore_cleanup_errors=True) as work:
        root=Path(work)
        key=Ed25519PrivateKey.generate()
        f=Foundation(root/"meta",root/"vault",root/"ledger",root/"events")
        case=create_case(f.db,"OTRF private development")
        eid=f.register(case,source.name,raw,"Research intake","Pinned OTRF member",lambda:key,str(uuid.uuid4()))
        count=f.ingest(case,eid,"OTRF_WINDOWS")
        rows=sorted(capture(f,case)["snapshot"],key=lambda e:e["source_row"])
        first,second=rows[:2]
        assert [e["original_timestamp"] for e in (first,second)]==[
            "2020-10-28T07:19:03.511Z","2020-10-28T07:19:09.046Z"]
        assert second["provenance"]["locator"]["byte_start"]==len(raw.splitlines(keepends=True)[0])
        assert first["provenance"]["locator"]["byte_end"]==second["provenance"]["locator"]["byte_start"]
        a,b=first["event_id"],second["event_id"]
        for n,(ids,skew,expected) in enumerate((
            ([a,b],0,"VERIFIED"),([b,a],0,"REFUTED"),([a,b],3000,"INSUFFICIENT")
        )):
            claim=dict(type="EVENT_SEQUENCE",event_ids=ids,clock_uncertainty_ms=skew)
            path=root/f"external-{n}.ptbundle"
            export_bundle(path,manifest(f,case,claim),key)
            result=subprocess.run([sys.executable,str(Path("replay_bundle.py").resolve()),str(path),"--graph",
                                   "--trusted-key",key.public_key().public_bytes_raw().hex()],cwd=root,check=True,capture_output=True,timeout=15)
            g=json.loads(result.stdout)
            observed=g["nodes"][g["root"]]["status"]
            assert observed==expected
            print(count,[next(e["source_row"] for e in rows if e["event_id"]==i) for i in ids],skew,observed)



if __name__=="__main__":
    main()
