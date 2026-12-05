"""Small new synthetic author-review packet with blank evaluation labels."""
import hashlib
from pathlib import Path
import uuid

from ai_assistant.gated import capture
from benchmark.dataset import csv_bytes
from benchmark.evaluate import write_json
from case_registry import create_case
from vault.registration import Foundation

SOURCES = {
    "library": {
        "UPI": [
            ["2026-05-03T08:13:00Z","fiction-library","fiction-print","45.75","SUCCESS","library-a","Print invoice"],
            ["2026-05-03T08:16:00Z","fiction-library","fiction-print","45.75","SUCCESS","library-b","Second receipt"],
            ["2026-05-03T08:20:00Z","fiction-library","fiction-print","45.75","FAILED","library-c","Declined"],
        ],
        "CDR": [["2026-05-03T08:11:00Z","fiction-print","fiction-library",32,"library-call"]],
    },
    "observatory": {
        "UPI": [
            ["2026-05-04T17:10:00Z","fiction-observatory","fiction-supply","62.10","SUCCESS","scope-x","Receipt"],
            ["2026-05-04T17:10:00Z","fiction-observatory","fiction-supply","62.10","FAILED","scope-x","Reconciliation"],
        ],
        "CHAT": [["2026-05-04T17:06:00Z","fiction-observatory","fiction-supply","Delivery kab aayegi?"]],
        "SYSLOG": [
            ["2026-05-04T17:07:00Z","fiction-observatory","192.0.2.10","REQUEST","Request observed"],
            ["2026-05-04T17:07Z","fiction-observatory","192.0.2.10","REVIEW","Review pane opened"],
        ],
    },
}


def foundation(root):
    return Foundation(root/"meta.sqlite3",root/"vault",root/"ledger.sqlite3",root/"events.sqlite3")


def worksheet(cases, events):
    library=dict(type="TRANSFER",sender="fiction-library",receiver="fiction-print",
                 amount_minor=4575,currency="INR",status="SUCCESS")
    observatory=dict(type="TRANSFER",sender="fiction-observatory",receiver="fiction-supply",
                     amount_minor=6210,currency="INR",status="SUCCESS",transaction_id="scope-x")
    anchor=events["library"]["UPI:2"]
    chat=events["observatory"]["CHAT:2"]
    request=events["observatory"]["SYSLOG:2"]
    review=events["observatory"]["SYSLOG:3"]
    definitions=[
        ("library","MULTI","Find all successful INR 45.75 library-to-print payments.",library),
        ("library","SINGLE","Find the library-a successful receipt.",dict(library,transaction_id="library-a")),
        ("library","AMBIGUOUS_SINGULAR","Does the evidence identify a single successful INR 45.75 library-to-print payment?",library),
        ("library","MISSING","Find the alleged successful library-z receipt.",dict(library,transaction_id="library-z")),
        ("library","ATOMIC","Did library-c succeed?",dict(library,transaction_id="library-c")),
        ("library","ATOMIC","Was the directed print-to-library call before library-a?",
         dict(type="CALL_BEFORE",party_a="fiction-print",party_b="fiction-library",direction="A_TO_B",anchor_event_id=anchor)),
        ("observatory","ATOMIC","Did scope-x succeed?",observatory),
        ("observatory","ATOMIC","Was the delivery chat strictly before the request?",dict(type="TIME_ORDER",first_event_id=chat,second_event_id=request)),
        ("observatory","ATOMIC","Was the request strictly before the review pane opened?",dict(type="TIME_ORDER",first_event_id=request,second_event_id=review)),
    ]
    return [dict(id=f"q{i:02}",case=code,case_id=cases[code],category=category,question=question,scope=scope,
                 expected_verdict="",expected_claims=[],evidence_references=[],rationale="",
                 ai_assistance="",ai_notes="",author="",confirmed=False)
            for i,(code,category,question,scope) in enumerate(definitions,1)]


def prepare_packet(root, key):
    cases, events, hashes = {}, {}, {}
    for code,sources in SOURCES.items():
        f=foundation(root/"workspace"/code)
        case=cases[code]=create_case(f.db,code)
        folder=root/"evidence"/code
        folder.mkdir(parents=True)
        for kind,rows in sources.items():
            path=folder/(kind+".csv")
            raw=csv_bytes(kind,rows)
            path.write_bytes(raw)
            hashes[path.relative_to(root).as_posix()]=hashlib.sha256(raw).hexdigest()
            eid=f.register(case,path.name,raw,"Synthetic author-review intake","",lambda:key,str(uuid.uuid4()))
            f.ingest(case,eid,kind)
        snap=capture(f,case)
        events[code]={f'{e["source_type"]}:{e["provenance"]["logical_record"]}':e["event_id"]
                      for e in snap["snapshot"]}
        write_json(folder/"observations.json",snap["snapshot"])
    rows=worksheet(cases,events)
    write_json(root/"author-worksheet.json",rows)
    write_json(root/"dataset.json",dict(cases=cases,evidence_sha256=hashes,
               questions=[{k:r[k] for k in ("id","case","case_id","category","question","scope")} for r in rows]))
