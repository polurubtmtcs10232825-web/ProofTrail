# Phase 5/6 verification

Status: **PARTIAL**.

Phase 5 has a functional bounded VDEA core, explicit verifier feedback, contradiction/missing-evidence fields, original-proposition preservation, and regression tests. A full benchmark-arm comparison and external expert review were not performed.

Phase 6 has common provider envelopes, immutable comparison snapshots, examiner selection provenance, and deterministic profiling primitives. The legacy Streamlit workflow and proof replay remain preserved. Continuous monitored-folder processing, full side-by-side UI, and an end-to-end dual-model export are not claimed complete.

The real Streamlit application started successfully on local port 8502. A bounded live provider smoke test completed for both models: Gemma 3 4B returned fenced JSON in 0.45 seconds (format-normalizable, not strict-native), and Qwen3-1.7B returned clean JSON in 3.80 seconds with native MLX-LM chat-template configuration and thinking disabled. This is a provider smoke test, not a forensic accuracy evaluation.

Completed-file monitoring is implemented in `ai_assistant/folder_monitor.py`: explicit case/directory authorization, real-path boundary checks, symlink rejection, stable-file polling, persistent state, SHA-256 deduplication, custody registration, ingestion, and pause/stop status. The tested scope is completed local files; Streamlit refresh/polling remains examiner-triggered rather than a background daemon.

Dual-model report assembly is implemented in `reports/dual_model_report.py`. A development Markdown, JSON, and PDF artifact was generated under ignored `training_runs/prooftrail-fm-v1/final-eval/`. The artifact is synthetic and does not constitute an independent forensic evaluation.

The required 8-diagnostic plus 16-fresh-case aggregate evaluation was attempted with all four model configurations, but the longer MLX batch exceeded the bounded execution window before producing a complete artifact. No aggregate model metric is claimed from that attempt.

Model status: Gemma 3 4B remains production-capable in the existing application. Qwen3-1.7B and its 150-step adapter remain experimental; the adapter digest is `640c1d4decfcd88f2c61bb6d1a1234bbde6b7de3da824ff1763286243bb47793`, and the historical matched result is 0/8 valid outputs.
