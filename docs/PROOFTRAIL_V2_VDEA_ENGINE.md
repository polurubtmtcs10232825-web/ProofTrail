# VDEA engine

`ai_assistant/vdea.py` implements bounded verifier-directed acquisition. Retrieval receives machine-readable missing/contradictory feedback, the original hypothesis is retained, and every action is recorded. Terminal verification, no progress, unsupported scope, and resource exhaustion are explicit stopping reasons. The engine is model-independent and does not replace the deterministic verifier.
