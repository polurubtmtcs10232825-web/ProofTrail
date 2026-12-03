# Phase 4 verification

Benchmark implementation passed the automated and isolation checks. The [experimental results](EXPERIMENTAL_RESULTS.md) separately record inference completion, provisional claim scoring and outstanding human review.

## Checkpoint and test environment

Before implementation, the Phase 3 suite passed 84 tests with one skip. The reviewed Phase 3 files were selectively committed as **3a213dd** on **prooftrail-research-v2** using the configured repository identity. Phase 4 changes are left available for review and nothing was pushed.

Used the pinned Windows AMD64 environment with Python 3.15.2, Ollama 0.40.19 and the already installed Gemma 3 4B artifact. NVIDIA reported RTX A1000, 8,188 MiB and driver 582.08. The configuration lists the supplied CPU and RAM inventory and records 24 logical CPUs from Python. Hardware utilization during inference was not instrumented.

| Check | Actual result |
| --- | --- |
| Development smoke | Three live inference responses on one fictional development case |
| New automated tests | 10 passed, covering frozen dataset and disjoint splits, path isolation, resume and configuration drift, exact claim matching, provisional and human annotation scoring, abstention and zero denominators |
| First full run | 94 passed, 1 skipped in 14.97 seconds |
| Second full run | 94 passed, 1 skipped in 15.49 seconds |
| Outstanding test skip | Existing Windows symlink privilege check |
| Dependencies and whitespace | pip check and git diff --check passed |

The test-only resumption fixture mocks the model. Experimental inference used only the installed Ollama model. The benchmark used separate ignored directories and a synthetic-only signing key. No model download was performed.

Commands included the following from the repository root using the pinned environment:

```powershell
python -m benchmark.dataset
python -m benchmark.evaluate --split development --repeats 1 --budget 3
python -m benchmark.evaluate --split heldout --repeats 3
python -m benchmark.score heldout
python -m pip check
python -m pytest -q
python -m pytest -q
git diff --check
```

## Existing artifact preservation

SHA-256 matched before and after for events.sqlite3 (3C6D178565A979713D9363E9BB8753B183743734449440ABA620CEB2FA0C3E9C) and the existing proof JSON (69AB849AE4BA19884B7FAFB7905DC1A87BA3622A96F6972F91CEAE9E288D1B4C). Production files were not used as experiment inputs.

Added benchmark/dataset.py, benchmark/dataset_manifest.json, benchmark/answer_key.py, benchmark/evaluate.py, benchmark/score.py, tests/test_research_benchmark.py and the Phase 4 documents. Updated the roadmap, learning guide and .gitignore to exclude generated experiment artifacts. Model files, signing material and databases were not staged. The existing application, parser, verifier and proof code were preserved.
