"""Read-only checkpoint audit with two fixed forward passes, no optimizer."""
import json
import os
from pathlib import Path

from training.objective import encode, measure


def main():
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch
    from peft import PeftModel
    from transformers import AutoTokenizer, BitsAndBytesConfig, Gemma3ForConditionalGeneration

    root = Path("benchmark_runs/v2")
    smoke = root / "qlora-authored-2"
    config = json.loads((smoke/"run.json").read_text())
    tok = AutoTokenizer.from_pretrained(smoke/"adapter", local_files_only=True)
    samples = []
    for name,index in [("train",2),("validation",0)]:
        row = json.loads((root/f"{name}.jsonl").read_text(encoding="utf8").splitlines()[index])
        item = encode(tok, row)
        targets = [x for x in item["labels"] if x != -100]
        print(name,row["id"],"masked",item["labels"].count(-100),
              "targets",list(zip(targets, tok.convert_ids_to_tokens(targets))),
              repr(tok.decode(targets)),flush=True)
        samples.append(item)
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    torch.cuda.reset_peak_memory_stats()
    base = Gemma3ForConditionalGeneration.from_pretrained(config["model"], revision=config["revision"],
        local_files_only=True, device_map={"":0}, torch_dtype=dtype,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",
                          bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=dtype))
    adapter = PeftModel.from_pretrained(base,smoke/"adapter",local_files_only=True)
    for name, sample in zip(["train","validation"], samples):
        print(name,measure(adapter,[sample]),flush=True)
    print("allocated",torch.cuda.max_memory_allocated(),"reserved",torch.cuda.max_memory_reserved())


if __name__ == "__main__":
    main()
