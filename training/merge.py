"""Merge an actually trained adapter into its original full precision checkpoint."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from benchmark.phase5.expanded import REVISION


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("run",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    os.environ["HF_HUB_OFFLINE"]="1"
    import torch
    from peft import PeftModel
    from transformers import AutoProcessor, Gemma3ForConditionalGeneration
    run=args.run
    config=json.loads((run/"run.json").read_text())
    if json.loads((run/"metrics.json").read_text())["changed_tensors"]<1:
        raise ValueError("Missing weight-change evidence")
    if config.get("revision")!=REVISION or config.get("model")!="google/gemma-3-4b-it":
        raise ValueError("Expected the pinned Gemma checkpoint")
    adapter=run/"adapter/adapter_model.safetensors"
    fingerprint=hashlib.sha256(adapter.read_bytes()).hexdigest()
    if args.output.resolve().is_relative_to(run.resolve()):
        raise ValueError("Export into a fresh directory outside the training run")
    args.output.mkdir(parents=True,exist_ok=False)
    model=Gemma3ForConditionalGeneration.from_pretrained(config["model"],revision=config["revision"],
                                                          torch_dtype=torch.bfloat16,device_map={"":"cpu"},local_files_only=True)
    tuned=PeftModel.from_pretrained(model,run/"adapter",local_files_only=True)
    tuned.merge_and_unload(safe_merge=True).save_pretrained(args.output)
    AutoProcessor.from_pretrained(config["model"],revision=config["revision"],
                                  local_files_only=True).save_pretrained(args.output)
    for name in ("chat_template.jinja","tokenizer_config.json"):
        original=run/"adapter"/name
        if original.is_file():
            (args.output/name).write_bytes(original.read_bytes())
    (args.output/"prooftrail-provenance.json").write_text(json.dumps(
        dict(base=config["model"],revision=REVISION,adapter_sha256=fingerprint,run=config),indent=2))


if __name__=="__main__":
    main()
