"""Check instructor expectations against secure intake, scoped verification and replay."""
import gc
import json
import subprocess
import sys
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from ai_assistant.gated import capture
from ai_assistant.patterns import transfer_paths
from ai_assistant.scoped import run_scope
from benchmark.demo_corpus import ROOT, digest, generate, json_bytes
from benchmark.dataset import HEADERS
from case_registry import create_case
from reports.bound_proof import export_bundle, replay_bundle
from vault.registration import Foundation


def locator(ref):
    return f"{ref['source']}:{ref['logical_record']}"


def check(folder, keyfile, work):
    f=Foundation(work/"meta",work/"vault",work/"ledger",work/"events")
    case=create_case(f.db,folder.name)
    key=Ed25519PrivateKey.generate()
    public=key.public_key().public_bytes_raw()
    count=0
    for kind in HEADERS:
        path=folder/(kind+".csv")
        eid=f.register(case,path.name,path.read_bytes(),"Synthetic instructor","",lambda:key,str(uuid.uuid4()))
        f.ingest(case,eid,kind)
    snap=capture(f,case)
    ids={f"{e['source_type']}:{e['provenance']['logical_record']}":e["event_id"] for e in snap["snapshot"]}
    answers=json.loads(keyfile.read_text())
    paths=transfer_paths(snap["snapshot"])
    if not any([locator(r) for r in p["references"]] in (["UPI:2","UPI:5"],["UPI:3","UPI:5"]) for p in paths):
        raise ValueError("Missing expected two-hop path")
    for n,task in enumerate(answers["tasks"]):
        claim={k:ids[v[1:]] if isinstance(v,str) and v.startswith("@") else v for k,v in task["claim"].items()}
        scope=dict(case_id=case,operation="VERIFY",claim=claim)
        run=run_scope(snap,scope,"DETERMINISTIC",task["question"])
        decision=run["proposals"][0]["decision"]
        refs={locator(r) for r in decision["supporting_events"]+decision["contradictory_events"]}
        if decision["status"]!=task["verdict"] or refs!=set(task["locators"]):
            raise ValueError((folder,n,decision["status"],refs,task))
        bundle=work/f"claim-{n}.ptbundle"
        trusted=export_bundle(bundle,dict(snap,claim=claim,decision=decision),key)
        if replay_bundle(bundle,trusted_key=public,expected_digest=trusted)!=decision:
            raise ValueError("Replay changed decision")
        if folder.name=="classroom-short" and n==0:
            proc=subprocess.run([sys.executable,str(Path("replay_bundle.py").resolve()),str(bundle.resolve()),
                                 "--trusted-key",public.hex()],cwd=work,check=True,capture_output=True)
            if json.loads(proc.stdout)!=decision:
                raise ValueError("Standalone replay mismatch")
        count+=1
    return dict(events=len(ids),decisions=count,replays=count,expected_graph_path=True)


def main():
    files=generate()
    results={}
    for name in sorted(files):
        if not name.endswith("/brief.json"):
            continue
        folder=(ROOT/name).parent
        keyname="kyc-short" if folder.name=="classroom-short" else folder.parent.name+"-"+folder.name
        with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            results[keyname]=check(folder,ROOT/"instructor"/(keyname+".json"),Path(tmp))
            gc.collect()
    (ROOT/"validation.json").write_bytes(json_bytes(results))
    print(json.dumps(results,indent=2))
    dest=ROOT.parent/"prooftrail-classroom.zip"
    with ZipFile(dest.with_suffix(".tmp"),"w",ZIP_DEFLATED) as archive:
        for name in sorted([*files,"manifest.json","validation.json"]):
            archive.writestr(ZipInfo(name),(ROOT/name).read_bytes(),compress_type=ZIP_DEFLATED)
        for name in ("CLASSROOM_DEMONSTRATION","EXTERNAL_DATASETS"):
            path=Path("docs")/(name+".md")
            archive.writestr(ZipInfo(path.as_posix()),path.read_bytes(),compress_type=ZIP_DEFLATED)
    with ZipFile(dest.with_suffix(".tmp")) as archive:
        if archive.testzip() or any(digest(archive.read(name))!=meta["sha256"] for name,meta in files.items()):
            raise ValueError("Archive verification failed")
    dest.with_suffix(".tmp").replace(dest)
    dest.with_suffix(".sha256").write_text(digest(dest.read_bytes())+"  "+dest.name+"\n")
    print(dest)


if __name__=="__main__":
    main()
