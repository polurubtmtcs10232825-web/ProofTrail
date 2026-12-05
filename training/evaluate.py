"""Matched HF development evaluation for the untuned checkpoint or a saved adapter."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--adapter-run",type=Path)
    args=p.parse_args()
    import torch
    from peft import PeftModel
    from transformers import AutoTokenizer, BitsAndBytesConfig, Gemma3ForConditionalGeneration
    from ai_assistant.compact import decode
    from benchmark.phase5.score_v2 import score
    from benchmark.phase5.v2 import ROOT
    from time import perf_counter
    revision="093f9f388b31de276ce2de164bdc2081324b9767"
    model_id="google/gemma-3-4b-it"
    dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    model=Gemma3ForConditionalGeneration.from_pretrained(model_id,revision=revision,torch_dtype=dtype,
          device_map={"":0},quantization_config=BitsAndBytesConfig(load_in_4bit=True,
          bnb_4bit_quant_type="nf4",bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=dtype))
    tok=AutoTokenizer.from_pretrained(model_id,revision=revision)
    folder=ROOT/"eval-untuned"
    if args.adapter_run:
        run=args.adapter_run
        if json.loads((run/"run.json").read_text())["revision"]!=revision:
            raise ValueError("Unmatched model revision")
        model=PeftModel.from_pretrained(model,run/"adapter")
        digest=hashlib.sha256((run/"adapter/adapter_model.safetensors").read_bytes()).hexdigest()
        folder=run/f"eval-{digest}"
    folder.mkdir(exist_ok=True)
    model.eval()
    scores=[]
    for line in (ROOT/"validation.jsonl").read_text(encoding="utf8").splitlines():
        row=json.loads(line)
        path=folder/(hashlib.sha256(line.encode()).hexdigest()+".json")
        if not path.exists():
            ids=tok.apply_chat_template([dict(role="user",content=row["prompt"])],tokenize=True,
                                        add_generation_prompt=True,return_tensors="pt").to("cuda")
            start=perf_counter()
            with torch.inference_mode():
                out=model.generate(ids,do_sample=False,max_new_tokens=96)
            raw=tok.decode(out[0,ids.shape[1]:],skip_special_tokens=True)
            elapsed=perf_counter()-start
            ctx=json.loads(row["prompt"].split("\n",1)[1])["evidence"]
            try:
                refs=decode(raw,ctx)
            except ValueError:
                refs=None
            staged=path.with_suffix(".tmp")
            staged.write_text(json.dumps(dict(raw=raw,refs=refs,seconds=elapsed)),encoding="utf8")
            staged.replace(path)
        cached=json.loads(path.read_text(encoding="utf8"))
        scores.append((cached["refs"],json.loads(row["response"])["refs"],cached["seconds"]))
    print(score(scores))


if __name__=="__main__":
    main()
