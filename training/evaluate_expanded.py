"""Matched offline held-development evaluation of the expanded claim contract."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter

from benchmark.phase5.expanded import REVISION, ROOT, parse_response
from benchmark.phase5.score_v2 import score
from benchmark.phase5.balanced import FORMAT_EXAMPLES, ROOT as NEW_ROOT


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--adapter-run",type=Path)
    p.add_argument("--limit",type=int,default=120)
    p.add_argument("--confirmation",action="store_true")
    p.add_argument("--diagnostic",action="store_true")
    p.add_argument("--few-shot",action="store_true")
    p.add_argument("--constrained",action="store_true")
    args = p.parse_args()
    if args.constrained and (not args.confirmation or args.few_shot):
        p.error("Use constrained confirmation alone")
    if args.few_shot and not args.confirmation:
        p.error("Few-shot results use the separate confirmation protocol")
    os.environ["HF_HUB_OFFLINE"]="1"
    import torch
    from peft import PeftModel
    from transformers import AutoTokenizer, BitsAndBytesConfig, Gemma3ForConditionalGeneration

    model_id="google/gemma-3-4b-it"
    dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    options=dict(revision=REVISION,local_files_only=True)
    base=Gemma3ForConditionalGeneration.from_pretrained(model_id,**options,torch_dtype=dtype,device_map={"":0},
           quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",
                 bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=dtype))
    tokenizer=AutoTokenizer.from_pretrained(model_id,**options)
    model, tag = base, "untuned"
    if args.adapter_run:
        run = args.adapter_run
        info = json.loads((run/"run.json").read_text())
        if info["revision"]!=REVISION or info.get("objective")!="assistant-token-v1":
            raise ValueError("Unmatched training run")
        model=PeftModel.from_pretrained(base,run/"adapter",local_files_only=True)
        tag=hashlib.sha256((run/"adapter/adapter_model.safetensors").read_bytes()).hexdigest()
    model.eval()
    if args.confirmation:
        protocol = "few-shot-v1" if args.few_shot else "plain-v1"
        if args.constrained:
            protocol = "finite-json-v1"
        folder = NEW_ROOT/"confirmation-runs"/protocol/tag
        source = NEW_ROOT/"confirmation.jsonl"
        start_row = 0 if args.diagnostic else 6
        if args.diagnostic and args.limit > 6:
            p.error("The diagnostic partition is six rows")
    else:
        folder = ROOT/"eval-1"/tag
        source = ROOT/"validation.jsonl"
        start_row = 0
    folder.mkdir(parents=True,exist_ok=True)
    groups=defaultdict(list)
    for line in source.read_text(encoding="utf8").splitlines()[start_row:start_row+args.limit]:
        row=json.loads(line)
        path=folder/(hashlib.sha256(line.encode()).hexdigest()+".json")
        if not path.exists():
            prompt = row["prompt"]
            if args.few_shot:
                contract, packet = prompt.split("\n",1)
                prompt = contract + FORMAT_EXAMPLES + "\n" + packet
            ids=tokenizer.apply_chat_template([dict(role="user",content=prompt)],tokenize=True,
                        add_generation_prompt=True,return_tensors="pt").to(model.device)
            start=perf_counter()
            with torch.inference_mode():
                options={}
                if args.constrained:
                    from training.constraint import constraint
                    options["prefix_allowed_tokens_fn"]=constraint(tokenizer,ids.shape[1],row)
                out=model.generate(ids,do_sample=False,max_new_tokens=96,**options)
            if args.confirmation:
                torch.cuda.synchronize()
            raw=tokenizer.decode(out[0,ids.shape[1]:],skip_special_tokens=True)
            staging=path.with_suffix(".tmp")
            staging.write_text(json.dumps(dict(raw=raw,seconds=perf_counter()-start)),encoding="utf8")
            staging.replace(path)
        cached=json.loads(path.read_text())
        try:
            selected=parse_response(cached["raw"],row)["claims"]
        except ValueError:
            selected=None
        expected=json.loads(row["response"])["claims"]
        result=(None if selected is None else list(map(tuple,selected)),list(map(tuple,expected)),cached["seconds"])
        for name in ("all",row["kind"],row["category"],row["language"]):
            groups[name].append(result)
    for name,items in groups.items():
        metrics=score(items)
        positives=[selected for selected,expected,_ in items if expected]
        metrics["incorrect_abstention"]=sum(result==[] for result in positives)/len(positives) if positives else None
        if args.confirmation:
            metrics.update(positives=len(positives), negatives=len(items)-len(positives),
                           selected=sum(bool(sel) for sel,_,_ in items),
                           intentional_empty=sum(sel==[] for sel,_,_ in items),
                           exact_claims=sum(bool(expected) and sel==expected for sel,expected,_ in items),
                           citation_hits=sum(bool(expected) and bool(sel) and sel[0][1:]==expected[0][1:]
                                             for sel,expected,_ in items))
        print(name,metrics)


if __name__=="__main__":
    main()
