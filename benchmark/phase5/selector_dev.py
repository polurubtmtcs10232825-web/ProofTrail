"""Resumable development-only live transfer selector smoke."""
import argparse
import json
from time import perf_counter

from ai_assistant.compact import decode
from ai_assistant.local_model import generate
from benchmark.evaluate import model_metadata, write_json
from benchmark.phase5.v2 import ROOT, prompt, rank, scenario


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--limit",type=int,default=12)
    args=parser.parse_args()
    folder=ROOT/"selector-v1"
    folder.mkdir(parents=True,exist_ok=True)
    model=model_metadata(11434)["model"]["digest"]
    count=0
    for i in range(10):
        case,rows,_,tasks=scenario("validation",i)
        for j,(q,_,answers) in enumerate(tasks):
            path=folder/f"{model}-{i}-{j}.json"
            context=rank(case,rows,q,True,4)
            refs=[r["ref"] for r in context if r["source"]=="UPI"]
            payload=dict(model="gemma3:4b",stream=False,prompt=prompt(q,context),
                         format=dict(type="object",required=["refs"],additionalProperties=False,
                                     properties=dict(refs=dict(type="array",maxItems=3,items=dict(type="string",enum=refs)))),
                         options=dict(temperature=0,seed=42,num_ctx=2048,num_predict=96))
            if path.exists():
                if json.loads(path.read_text())["payload"]!=payload:
                    raise ValueError("Cached prompt/config mismatch")
                continue
            start=perf_counter()
            raw=generate("http://localhost:11434/api/generate",payload)
            try:
                selected=decode(raw,context)
            except ValueError:
                selected=None
            write_json(path,dict(payload=payload,raw=raw,selected=selected,expected=answers,seconds=perf_counter()-start))
            count+=1
            if count>=args.limit:
                return


if __name__=="__main__":
    main()
