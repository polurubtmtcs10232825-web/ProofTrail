"""Text-only Gemma QLoRA. Run in the isolated environment in MODEL_TRAINING.md."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from benchmark.phase5.expanded import REVISION, validate_pair

from training.objective import encode, measure, positions, token_loss

MODEL = "google/gemma-3-4b-it"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--revision", required=True)
    parser.add_argument("--arm", choices=("authored","teacher"),default="authored")
    parser.add_argument("--steps",type=int,default=2)
    parser.add_argument("--balanced",action="store_true")
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.revision != REVISION or args.steps<1:
        parser.error("Supply the pinned upstream revision and a positive step budget")
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import (AutoTokenizer, BitsAndBytesConfig, Gemma3ForConditionalGeneration,
                              Trainer, TrainingArguments, default_data_collator, set_seed)
    from transformers.trainer_utils import get_last_checkpoint
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA required")
    set_seed(42)
    root = args.dataset
    train = root / f"{args.arm}.jsonl"
    valid = root / "validation.jsonl"
    out = args.output
    if out.resolve().is_relative_to(Path("benchmark_runs/v2").resolve()):
        parser.error("The v2 artifact directory is reserved")
    out.mkdir(parents=True, exist_ok=True)
    config = dict(model=MODEL, revision=args.revision, licence="Gemma Terms of Use",
                  train_hash=hashlib.sha256(train.read_bytes()).hexdigest(),
                  validation_hash=hashlib.sha256(valid.read_bytes()).hexdigest(), steps=args.steps,
                  gpu=torch.cuda.get_device_name(), cuda=torch.version.cuda, quantization="NF4 double", objective="assistant-token-v1")
    config["pair_hashes"] = {
        arm: hashlib.sha256((root / f"{arm}.jsonl").read_bytes()).hexdigest()
        for arm in ("authored","teacher")
    }
    learning_rate = 1e-4 if args.balanced else 2e-4
    warmup = 3 if args.balanced else 0
    if args.balanced:
        config.update(protocol="balanced-v2", learning_rate=learning_rate,
                      warmup_steps=warmup, scheduler="linear", seed=42, accumulation=8)
    identity = out/"run.json"
    if any(path != identity for path in out.iterdir()) and (not identity.exists() or json.loads(identity.read_text())!=config or not args.resume):
        raise ValueError("Existing experiment or changed training inputs")
    if args.balanced and args.resume:
        checkpoint = get_last_checkpoint(str(out))
        if checkpoint is None or int(Path(checkpoint).name.rsplit("-",1)[-1])>=args.steps:
            raise ValueError("Resume requires an unfinished checkpoint")
    identity.write_text(json.dumps(config,indent=2))
    tok = AutoTokenizer.from_pretrained(MODEL, revision=args.revision, local_files_only=True)

    def load(path):
        return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]

    authored, teacher = load(root / "authored.jsonl"), load(root / "teacher.jsonl")
    selected = authored if args.arm == "authored" else teacher
    if args.balanced:
        from benchmark.phase5.balanced import check_pair, exposure_indices
        check_pair(authored,teacher)
        sched = exposure_indices(len(selected),args.steps)
        training = [dict(encode(tok,selected[index]), exposure=slot) for slot,index in enumerate(sched)]
        (out/"planned-exposure.json").write_text(json.dumps([selected[i]["id"] for i in sched]))
    else:
        validate_pair(authored, teacher, args.steps * 8)
        training = [encode(tok,row) for row in selected]
    validation = [encode(tok, row) for row in load(valid)]
    if not validation:
        raise ValueError("Validation data required")
    dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    quant=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",bnb_4bit_use_double_quant=True,
                             bnb_4bit_compute_dtype=dtype)
    base=Gemma3ForConditionalGeneration.from_pretrained(MODEL,revision=args.revision,
                 torch_dtype=dtype,device_map={"":0},quantization_config=quant, local_files_only=True)
    base.config.use_cache=False
    base=prepare_model_for_kbit_training(base,use_gradient_checkpointing=True)
    targets=[name for name,_ in base.named_modules() if "language_model" in name and name.endswith(("q_proj","v_proj"))]
    if not targets:
        raise RuntimeError("Language attention targets unavailable")
    model=get_peft_model(base,LoraConfig(r=8,lora_alpha=16,target_modules=targets,task_type="CAUSAL_LM"))
    params={n:p for n,p in model.named_parameters() if p.requires_grad}
    if not params or any("language_model" not in n or "lora_" not in n for n in params):
        raise RuntimeError("Unexpected trainable components")
    before={n:p.detach().cpu().clone() for n,p in params.items()}
    checkpoint=get_last_checkpoint(str(out)) if args.resume else None
    class TokenTrainer(Trainer):
        def _get_train_sampler(self, train_dataset=None):
            if args.balanced:
                return torch.utils.data.SequentialSampler(self.train_dataset if train_dataset is None else train_dataset)
            return super()._get_train_sampler(train_dataset)
        def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
            inputs = dict(inputs)
            exposure = inputs.pop("exposure",None)
            if exposure is not None:
                with (out/"actual-exposure.jsonl").open("a",encoding="utf8") as log:
                    for slot in exposure.tolist():
                        log.write(json.dumps(dict(slot=slot,id=selected[sched[slot]]["id"],
                                                  preceding_step=self.state.global_step))+"\n")
            inputs["logits_to_keep"] = positions(inputs["labels"])
            return super().compute_loss(model, inputs, return_outputs, num_items_in_batch)

    trainer=TokenTrainer(compute_loss_func=token_loss,model=model,train_dataset=training,eval_dataset=validation,data_collator=default_data_collator,
        args=TrainingArguments(output_dir=str(out),max_steps=args.steps,per_device_train_batch_size=1,
             per_device_eval_batch_size=1,gradient_accumulation_steps=8,gradient_checkpointing=True,
             learning_rate=learning_rate,warmup_steps=warmup,lr_scheduler_type="linear",
             remove_unused_columns=not args.balanced,save_steps=min(10,args.steps),logging_steps=1,report_to="none",
             bf16=dtype==torch.bfloat16,fp16=dtype==torch.float16,prediction_loss_only=True))
    trainer.model_accepts_loss_kwargs = False
    if trainer.accelerator.num_processes != 1 or trainer.accelerator.gradient_accumulation_steps != 1:
        raise RuntimeError("Token reducer expects single-process Trainer-managed accumulation")
    torch.cuda.reset_peak_memory_stats()
    loss_sample = [{k:v for k,v in row.items() if k!="exposure"} for row in training[:4]]
    before_train = measure(model, loss_sample)
    before_validation = measure(model, validation[:4])
    result=trainer.train(resume_from_checkpoint=checkpoint)
    metrics=dict(result.metrics, fixed_train_before=before_train, fixed_validation_before=before_validation,
                 fixed_train_after=measure(model, loss_sample), fixed_validation_after=measure(model, validation[:4]),
                 peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                 peak_reserved_bytes=torch.cuda.max_memory_reserved(),
                 trainable=sum(p.numel() for p in params.values()),
                 changed_tensors=sum(not torch.equal(before[n],p.detach().cpu()) for n,p in params.items()))
    if not metrics["changed_tensors"]:
        raise RuntimeError("Adapter weights did not change")
    model.save_pretrained(out/"adapter")
    tok.save_pretrained(out/"adapter")
    (out/"metrics.json").write_text(json.dumps(metrics,indent=2))


if __name__=="__main__":
    main()
