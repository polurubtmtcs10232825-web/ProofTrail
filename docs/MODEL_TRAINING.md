# Gemma training and deployment

**Current status.** Phase 5 research is closed. Both balanced adapters were evaluated and retained for research. Earlier sections record successive milestones. [Final measurements and deployment decision](PHASE_5_VERIFICATION.md#final-closeout).

The student is google/gemma-3-4b-it, revision 093f9f388b31de276ce2de164bdc2081324b9767, under the Gemma Terms of Use. Access is gated. The model metadata was readable, while a weight request returned HTTP 401. The installed Ollama artifact supports inference. No training-compatible weights were retrieved and no GPU training measurement exists. [Upstream checkpoint](https://huggingface.co/google/gemma-3-4b-it).

After obtaining access, set HF_TOKEN privately in the training environment. Stop the local inference model with `ollama stop gemma3:4b`. From the repository root on CUDA WSL2 with Python 3.11 or 3.12:

    bash training/train-linux.sh --arm authored --steps 2
    bash training/train-linux.sh --arm authored --steps 100
    bash training/train-linux.sh --arm authored --steps 100 --resume
    bash training/train-linux.sh --arm teacher --steps 100

For Colab select a GPU runtime, copy the repository and accepted teacher JSONL if available, set the working directory to the repository root, configure an HF_TOKEN notebook secret and run:

    from google.colab import userdata
    import os
    os.environ["HF_TOKEN"] = userdata.get("HF_TOKEN")
    !bash training/train-linux.sh --arm authored --steps 2

Keep benchmark_runs/v2/qlora-* on persistent storage across sessions. The script creates an isolated environment. NF4 double quantization, language attention adapters of rank eight, batch one, accumulation eight, response-only labels, checkpointing and learning rate 0.0002 are configured. Inputs over 1024 tokens stop the job. Compare D/E with matched step and example budgets. Teacher sample count and duplication matter. Training emits run metadata, loss, eval loss, peak allocation, trainable count, changed-tensor count and adapter under the run directory. The Windows preflight below records the furthest executed training step.

After a successful teacher run, in that training environment, with llama.cpp converter dependencies and binaries installed:

    RUN=benchmark_runs/v2/qlora-teacher-100
    python training/merge.py "$RUN"
    python "$LLAMA_CPP/convert_hf_to_gguf.py" "$RUN/merged" --outtype f16 --outfile "$RUN/merged-f16.gguf"
    "$LLAMA_CPP/build/bin/llama-quantize" "$RUN/merged-f16.gguf" "$RUN/trained-q4.gguf" Q4_K_M
    cd "$RUN"
    printf 'FROM ./trained-q4.gguf\n' > Modelfile
    ollama create prooftrail-forensiclm:v1 -f Modelfile
    sha256sum trained-q4.gguf
    ollama show prooftrail-forensiclm:v1 --modelfile

Check that the FROM blob digest matches the trained GGUF checksum. Perform paired inference on identical development prompts before use. Supply specialized model output to the existing proposal verifier. Model generation alone cannot publish a finding. Export and deployment remain untested pending an adapter. [Gemma 3 conversion](https://github.com/ggml-org/llama.cpp/blob/master/docs/multimodal/gemma3.md).

Matched HF development evaluation uses the same NF4 configuration for all three HF arms. From the repository root run the following with the training interpreter. These commands require access to the checkpoint.

    python -m training.evaluate
    python -m training.evaluate --adapter-run benchmark_runs/v2/qlora-authored-100
    python -m training.evaluate --adapter-run benchmark_runs/v2/qlora-teacher-100

The HF comparison uses greedy unconstrained decoding. Ollama A/B use grammar-constrained generation and a different quantization. Compare HF arms with each other first.

## Historical Windows access preflight

The isolated interpreter at ..\phase5-training\Scripts\python.exe is Python 3.12.16 with torch 2.8.0+cu128. torch.cuda.is_available() returned True and the CUDA allocator reported 7,543,455,744 free bytes out of 8,585,216,000. Both environments passed pip check. PyTorch printed a Visual C++ Redistributable warning but imported and queried the device. Ollama was unloaded. The two-step smoke command exited at the gated configuration fetch with HTTP 401 before sample encoding, weight loading or any training step.

After granting the account model access, use PowerShell 7 from the repository root:

    $env:HF_TOKEN = Read-Host -MaskInput 'Hugging Face read token'
    ollama stop gemma3:4b
    ..\phase5-training\Scripts\python training/qlora.py --revision 093f9f388b31de276ce2de164bdc2081324b9767 --arm authored --steps 2 --resume

The smoke attempt created only run metadata. Successful training, weight conversion, CUDA memory under load and inference using a specialized Ollama artifact still require measurement.

## Current matched Windows pilot

The prior gated-access failure was resolved and the two-step run is verified in [the smoke audit](PHASE_5_FOLLOWUP.md). Earlier training commands describe the original experiment. Use these PowerShell commands for new runs from the repository root, after the approved teacher run has produced a fingerprinted pair folder:

    $pair = 'benchmark_runs/v2-claims-1/pairs/<printed pair fingerprint>'
    ollama stop gemma3:4b
    .\training\train-pilot.ps1 -Pair $pair -Arm authored -Steps 10
    .\training\train-pilot.ps1 -Pair $pair -Arm teacher -Steps 10

Add -Resume to the same command after an interruption. Each arm starts independently from the same cached revision. The pair must contain at least 80 unique accepted examples spanning 30 cases, with at least 20 examples per claim type and sufficient rows for the selected step budget. The trainer uses one GPU, batch one, accumulation eight, NF4, rank eight, FP32 CE for supervised tokens and the same seed and optimizer settings. Expect minutes per pilot on the 8 GB RTX A1000. The preserved smoke used about 7.47 GB peak allocated. The new pilot’s true peak and Windows shared residency need to be measured. Leave disk space for the existing 8.6 GB base cache plus several hundred MB for checkpoints per arm.

Evaluation commands, run only when ready:

    $py = '..\phase5-training\Scripts\python.exe'
    & $py -m training.evaluate_expanded
    & $py -m training.evaluate_expanded --adapter-run "$pair/qlora-authored-10"
    & $py -m training.evaluate_expanded --adapter-run "$pair/qlora-teacher-10"

Evaluation uses matched decoding and NF4 on development only. It reports exact typed selections, citation and scope correctness, abstention and latency, with category breakdowns. Invalid output earns no true positives. No new comparative result is available yet.

## Balanced Phase 5 follow-up

The completed 10-step runs used the same pinned Gemma, rank-eight QLoRA, NF4, token-weighted CE and 80 sample exposures per arm. Recorded training losses were 0.7321 authored and 0.8188 teacher-assisted, with runtimes of 89.65 and 91.00 seconds. Peaks were 6,177,614,848 and 6,178,622,464 allocated bytes respectively and 7,442,792,448 reserved bytes in both. Windows shared GPU residency was unmeasured. The saved adapter tensors were finite, all 68 B tensors were nonzero, and each adapter hash matched its checkpoint copy. Optimizer tensor states all recorded step 10.

| Artifact | SHA-256 |
| --- | --- |
| Authored data | 3adfb7e374d951475a55c3fdcb1abfb85a9f02a4e49ef5762b03000fa546cb78 |
| Teacher data | b0b7a9cd8cb8a2e2967457d8a243c293d9869908cc99003a2d723586777b19e1 |
| Shared validation | 45bb74096886cc059d9702d263d018fe112c7c11081a8cb43b0a22609c188e82 |
| Authored adapter and checkpoint copy | 5fe2139112b9903f6430756023da05ecdc17f841b49eef394e6f5e05071802d9 |
| Teacher adapter and checkpoint copy | e5f401606b9fed07f132b4d40a094459f38a3a7cda7c53fd6ded1bea328c759e |
| Authored optimizer | b879b5e8f9df4ec27dc53dd87e53ddf9d9891dd9f41aaacf6033d4d1272c6b55 |
| Teacher optimizer | b0c21ccd7ec591980fb6cb60c45c207b5ae01c957e46a4344effb9bce6c7c40a |

The separately fingerprinted v2-claims-2 condition has 42 positive and 42 empty finding rows per family, plus 36 explicit requests to verify a proposition even when the relevant records would lead to refutation, conflict or uncertain ordering. Both arms share all 288 IDs, scopes and answers. The teacher arm substitutes a previously validated question variant on 155 items and uses exactly the same authored prompt on the other 133. The local tokenizer preflight found a maximum 430 tokens including answers. This design tests limited assisted phrasing over matched training exposure. Positive transfer coverage is supplied by human-authored rules because the preserved teacher accepts contain none.

Run from the repository root in PowerShell:

    $app = '..\phase1a-verification\Scripts\python.exe'
    $train = '..\phase5-training\Scripts\python.exe'
    & $app -m benchmark.phase5.balanced
    ollama stop gemma3:4b
    .\training\train-balanced.ps1 -Arm authored -Steps 54
    .\training\train-balanced.ps1 -Arm teacher -Steps 54

Each run starts at the pinned base and sees 432 rows, or 1.5 passes. It uses seed 42, rank 8, batch 1, accumulation 8, three warmup steps and linear decay from 0.0001. This lowers the peak learning rate from the short proof-of-operation run and gives adaptation more than one pass without requiring large repeated exposure. Checkpoints are saved every ten steps plus the final step. Add -Resume for the same unfinished run. Planned and attempted exposures are logged, and interrupted attempts may repeat slots from the last checkpoint. Training and holdout-monitoring loss use the same assistant-token reduction on fixed slices. Both runs need an idle CUDA GPU and cached base weights.

Run a matched confirmation condition across all three arms. The default below uses plain strict prompting. For the alternative protocol add --few-shot to all three Python calls and report that protocol separately.

    & $train -m training.evaluate_expanded --confirmation
    & $train -m training.evaluate_expanded --confirmation --adapter-run benchmark_runs/v2-claims-2/qlora-authored-54
    & $train -m training.evaluate_expanded --confirmation --adapter-run benchmark_runs/v2-claims-2/qlora-teacher-54

Metrics report counts for validity, proposed and expected claims, exact scope, correct citations, abstention and latency, with per-family, category and language slices. Malformed output contributes no hit and does not count as abstention. Selection should require positive recall across all three claim types and inspect missed and wrong citations, particularly for conflicts and ambiguity. Compare precision on matched prompts before deciding whether an increase in recall justifies the extra proposals. The authored adapter leads the original comparison and is the first candidate to retest. Neither existing adapter has adequate coverage for promotion.

### Conversion after selection

Merge only the selected adapter, to a fresh directory, after its proposal validation. The merge preserves pinned base identity, adapter hash and Gemma template files. Pin and record the local llama.cpp converter revision. Compare the exported GGUF chat template against the saved Gemma template and check tokenization with a synthetic prompt before assessing quantized results.

    $run = 'benchmark_runs/v2-claims-2/qlora-authored-54'
    $export = 'benchmark_runs/v2-claims-2/authored-export'
    & $train -m training.merge $run --output "$export/merged"
    & $train "$env:LLAMA_CPP/convert_hf_to_gguf.py" "$export/merged" --outtype f16 --outfile "$export/model-f16.gguf"
    & "$env:LLAMA_CPP/build/bin/Release/llama-quantize.exe" "$export/model-f16.gguf" "$export/model-q4.gguf" Q4_K_M
    Set-Content -Path "$export/Modelfile" -Value 'FROM ./model-q4.gguf'
    ollama create prooftrail-forensiclm-candidate:phase5 -f "$export/Modelfile"
    Get-FileHash "$export/model-q4.gguf"
    ollama show prooftrail-forensiclm-candidate:phase5 --modelfile

For parity testing, use the same Gemma template as HF. One option is to render the saved tokenizer chat template locally and submit the serialized prompt through Ollama raw mode with the corresponding end-of-turn stop. Bind research aliases server-side to the frozen case, pass resulting proposals through the deterministic verifier and check replay before enabling any candidate. The production proposer and model stay available throughout. No conversion or deployment was run. [Gemma conversion](https://github.com/ggml-org/llama.cpp/blob/master/docs/multimodal/gemma3.md) · [Ollama GGUF import](https://docs.ollama.com/import).

## Completed 54-step runs

The actual ID traces matched the planned schedule in both arms. The trainer consumed a 432-row materialized training list once, hence epoch 1.0. That list contained all 288 original IDs once plus 144 of those IDs a second time, hence 1.5 corpus passes. Both optimizers reached step 54. Dataset hashes matched run metadata and final adapter hashes matched checkpoint-54. All 136 tensors were finite in each adapter, all 68 zero-initialized B tensors had updates, and both runs recorded 136 changed tensors.

| Arm | Runtime s | Training loss | CUDA allocated peak bytes | CUDA reserved peak bytes | Adapter SHA-256 |
|---|---:|---:|---:|---:|---|
| Authored | 524.8349 | 0.543435 | 6188814336 | 7442792448 | a465c467329797e93706db39e888ba66bf446d0885ff8031d1282461bf4bdc6e |
| Teacher-assisted | 543.4591 | 0.551128 | 6190731776 | 7442792448 | fbde1812d3d20806148267cc1682aa88be9e76615d2a67440aa2e14a501d48b2 |

Both use the pinned Gemma revision 093f9f388b31de276ce2de164bdc2081324b9767 and the same saved chat template SHA-256 e0a1e0983c75b0198f1045cbb20c64506a9ffb30925bd44feba0b91acf2d4f43. Earlier pending-run instructions and access failures describe historical checkpoints. The adapters are retained for research.
