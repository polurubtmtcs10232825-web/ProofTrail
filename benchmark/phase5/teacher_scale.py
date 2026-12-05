"""Explicitly authorized synthetic-only scale-up with durable pre-send reservations."""
import argparse
from collections import Counter
import hashlib
import http.client
import json
import os
import sqlite3

from benchmark.phase5.expanded import ROOT, TYPES, examples, parse_response, publish, validate_pair
from benchmark.phase5.teacher import MODEL, ROOT as LEGACY, RESERVE
from benchmark.phase5.v2 import dump
from reports.bound_proof import unique_object

MAX_REQUESTS = 510
OUTPUT = 192
SHARE = 120


def pilot_count():
    path = LEGACY / "teacher.sqlite"
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True) as db:
        return db.execute("SELECT count(*) FROM calls").fetchone()[0]


def plan(n):
    if not 1 <= n <= MAX_REQUESTS:
        raise ValueError("Request cap exceeded")
    return (pilot_count()+n)*RESERVE/1_000_000


def request_body(row):
    # Teacher chooses between independently authored scope-preserving variants.
    payload = json.loads(row["prompt"].split("\n",1)[1])
    payload["question_variants"] = [
        json.loads(prompt.split("\n",1)[1])["question"] for prompt in row["variants"][1:]]
    message = ("Solve the question. Choose variant 1 or 2 for the paired training prompt. "
               'Return JSON {"variant":1,"answer":{"claims":[]}} with the correct answer. '
               + row["prompt"].split("\n",1)[0] + "\n" + dump(payload))
    if len(message.encode())+128 > 4096:
        raise ValueError("Prompt exceeds input reservation")
    return dict(model=MODEL,temperature=0,max_tokens=OUTPUT,thinking={"type":"disabled"},
                response_format={"type":"json_object"},messages=[dict(role="user",content=message)])


def assess(row, result):
    selected = result["choices"][0]
    if result.get("model")!=MODEL or selected["finish_reason"]!="stop":
        raise ValueError("wrong model or incomplete generation")
    value = json.loads(selected["message"]["content"],object_pairs_hook=unique_object)
    if not isinstance(value,dict) or set(value)!={"variant","answer"} or type(value["variant"]) is not int or value["variant"] not in (1,2):
        raise ValueError("invalid envelope")
    answer = dump(value["answer"])
    if parse_response(answer,row)!=json.loads(row["response"]):
        raise ValueError("scenario or scope mismatch")
    return dict(row,prompt=row["variants"][value["variant"]],response=answer)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--limit",type=int,default=MAX_REQUESTS)
    p.add_argument("--approved-total-usd",type=float)
    p.add_argument("--export",action="store_true")
    args = p.parse_args()
    ceiling = plan(args.limit)
    print(f"Cumulative reservation USD {ceiling:.4f}; no automatic retries.")
    if not args.export and args.approved_total_usd is None:
        return
    rows = list(examples("train"))
    by_id = {r["id"]:r for r in rows}
    quotas = Counter()
    ROOT.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(ROOT/"deepseek-scale.sqlite") as db:
        db.execute("CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY, request TEXT UNIQUE, result TEXT, reason TEXT)")
        if not args.export:
            if not ceiling <= args.approved_total_usd <= 0.85:
                p.error("Approved cumulative USD amount must cover reservations and be at most 0.85")
            key = os.environ["DEEPSEEK_API_KEY"]
            for row in rows:
                request = dump(request_body(row))
                db.execute("BEGIN IMMEDIATE")
                used = db.execute("SELECT id FROM calls").fetchall()
                quotas = Counter(by_id[i]["kind"] for (i,) in used)
                if len(used)>=args.limit or min(quotas[k] for k in TYPES)>=170:
                    db.rollback()
                    break
                if quotas[row["kind"]] >= (args.limit+2)//3:
                    db.rollback()
                    continue
                previous = db.execute("SELECT request FROM calls WHERE id=?",(row["id"],)).fetchone()
                if previous and previous[0]!=request:
                    raise ValueError("Recorded request drift")
                inserted = db.execute("INSERT OR IGNORE INTO calls VALUES(?,?,NULL,'reserved')",(row["id"],request))
                db.commit()
                if not inserted.rowcount:
                    continue
                conn = http.client.HTTPSConnection("api.deepseek.com",timeout=45)
                try:
                    conn.request("POST","/chat/completions",request.encode(),
                                 {"Authorization":"Bearer "+key,"Content-Type":"application/json"})
                    response = conn.getresponse()
                    if response.status!=200:
                        reason, result = f"HTTP {response.status}", None
                    else:
                        result = json.loads(response.read(65537))
                        try:
                            assess(row,result)
                            reason = "accepted"
                        except (ValueError,TypeError,KeyError,IndexError):
                            reason = "rejected by independent label or schema"
                    db.execute("UPDATE calls SET result=?,reason=? WHERE id=?",(dump(result),reason,row["id"]))
                    db.commit()
                    if response.status in (401,402,403,429):
                        raise RuntimeError(reason)
                finally:
                    conn.close()
        accepted = {kind:[] for kind in TYPES}
        for ident, request, result in db.execute("SELECT id,request,result FROM calls WHERE reason='accepted' ORDER BY id"):
            row = by_id[ident]
            if request!=dump(request_body(row)):
                raise ValueError("Recorded request drift")
            accepted[row["kind"]].append((row,assess(row,json.loads(result))))
        print({k:len(v) for k,v in accepted.items()})
        n = min(SHARE, *(len(accepted[k]) for k in TYPES))
        if n*len(TYPES) >= 80:
            paired = [accepted[k][i] for i in range(n) for k in TYPES]
            a,t = map(list,zip(*paired))
            validate_pair(a,t,80)
            fingerprint = hashlib.sha256(dump(paired).encode()).hexdigest()[:16]
            out = ROOT/"pairs"/fingerprint
            publish(out/"authored.jsonl",a)
            publish(out/"teacher.jsonl",t)
            publish(out/"validation.jsonl",examples("validation"))
            print(out)


if __name__ == "__main__":
    main()
