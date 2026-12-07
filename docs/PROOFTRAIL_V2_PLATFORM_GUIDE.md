# Platform guide

The existing Streamlit application remains the launch surface:

```bash
cd /Users/sujal/projects/ProofTrail
.venv/bin/streamlit run app.py
```

Local provider adapters are in `ai_assistant/providers.py`; deterministic evidence profiling is in `ai_assistant/profiling.py`; immutable comparison and examiner selection are in `ai_assistant/comparison.py`. Ollama Gemma remains the production-capable path. Qwen/MLX is experimental until semantic validity is demonstrated.
