"""Fixed direct-provider synthetic pilot. Persist worst-case reservations before I/O."""
import argparse
import http.client
from itertools import islice
import json
import os
import sqlite3

from benchmark.phase5.v2 import ROOT, dump, examples
from reports.bound_proof import unique_object

MODEL = "deepseek-flash"
INPUT_LIMIT = 4096
OUTPUT_LIMIT = 128
# Micro-USD, rounded up from peak uncached rates with a safety margin.
RESERVE = 1500
MAX_REQUESTS = 50


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--limit",type=int,choices=range(20,51),default=20,metavar="20..50")
    parser.add_argument("--approved-pilot",action="store_true")
    parser.add_argument("--free-openrouter", action="store_true")
    args=parser.parse_args()
    free=args.free_openrouter
    model="nvidia/nemotron-3-ultra-550b-a55b:free" if free else MODEL
    host="openrouter.ai" if free else "api.deepseek.com"
    ledger="free-openrouter" if free else "teacher"
    print(f"Lifetime pilot ceiling USD {(0 if free else args.limit*RESERVE/1e6):.4f}, zero automatic retries.")
    if not args.approved_pilot:
        return
    key=os.environ["OPENROUTER_API_KEY" if free else "DEEPSEEK_API_KEY"]
    ROOT.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(ROOT/f"{ledger}.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY, prompt TEXT, result TEXT, reason TEXT)")
    for row in islice(examples("train"),args.limit):
        message=row["prompt"]
        if len(message.encode())+128>INPUT_LIMIT:
            raise ValueError("Input exceeds conservative byte bound")
        db.execute("BEGIN IMMEDIATE")
        old=db.execute("SELECT prompt FROM calls WHERE id=?",(row["id"],)).fetchone()
        if old and old[0]!=message:
            raise ValueError("Prompt drift")
        if old or db.execute("SELECT COUNT(*) FROM calls").fetchone()[0]>=args.limit:
            db.rollback()
            continue
        db.execute("INSERT INTO calls VALUES(?,?,NULL,'reserved')",(row["id"],message))
        db.commit()
        payload=dict(model=model,temperature=0,max_tokens=OUTPUT_LIMIT,thinking={"type":"disabled"},
                     response_format={"type":"json_object"},messages=[dict(role="user",content=message)])
        if free:
            payload.pop("thinking")
            payload["provider"]=dict(enforce_distillable_text=True,allow_fallbacks=False,
                                     max_price=dict(prompt=0,completion=0))
        conn=http.client.HTTPSConnection(host,timeout=45)
        try:
            conn.request("POST","/api/v1/chat/completions" if free else "/chat/completions",dump(payload).encode(),{"Content-Type":"application/json","Authorization":"Bearer "+key})
            response=conn.getresponse()
            if response.status!=200:
                raise RuntimeError(f"Teacher HTTP {response.status}. Reservation retained.")
            result=json.loads(response.read(65537))
            choice=result["choices"][0]
            reason="invalid schema"
            try:
                value=json.loads(choice["message"]["content"],object_pairs_hook=unique_object)
                reason="accepted" if value==json.loads(row["response"]) else "scenario mismatch"
            except (ValueError,TypeError):
                pass
            if choice["finish_reason"]!="stop" or result["model"]!=model:
                reason="incomplete or model mismatch"
            db.execute("UPDATE calls SET result=?,reason=? WHERE id=?",(dump(result),reason,row["id"]))
            db.commit()
        finally:
            conn.close()
    with (ROOT/f"{ledger}-train.jsonl").open("w",encoding="utf8") as out:
        for ident,message,raw in db.execute("SELECT id,prompt,result FROM calls WHERE reason='accepted' ORDER BY id"):
            answer=json.loads(raw)["choices"][0]["message"]["content"]
            out.write(dump(dict(id=ident,prompt=message,response=answer))+"\n")
    db.close()


if __name__=="__main__":
    main()
