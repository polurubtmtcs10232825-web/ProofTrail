# ProofTrail

ProofTrail is an offline-first digital forensic investigation research prototype. It lets an examiner register original evidence, build a multi-source timeline, ask an open question in natural language, and export a report with independently replayable typed findings. It is designed for traceable evidence review under a trusted local examiner and host.

The production assistant uses the local base Ollama model **gemma3:4b**. Hybrid retrieval selects bounded groups of records for Gemma to examine. AI observations, interpretations and leads remain distinct from deterministic verification. A signed bundle can be replayed with a trusted public key or expected manifest digest.

ProofTrail accepts CDR, UPI, chat and system CSVs, bracketed WhatsApp text, JSON and JSONL application logs, RFC 5424 authentication logs, OTRF Windows exports, Zeek TCP/UDP connection JSONL and limited EML. See [supported profiles](docs/SUPPORTED_EVIDENCE.md) before importing.

## Start a local case

Use CPython 3.15 for the tested Windows dependency set. From the repository root in PowerShell:

    py -3.15 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -c requirements-win-py315.lock -r requirements.txt
    ollama pull gemma3:4b
    .\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1

Set a fresh local signing passphrase using [the user guide](docs/USER_GUIDE.md). Initial dependency and model downloads may need internet. With dependencies and model installed, processing can run locally. The evidence timeline and deterministic verifier remain usable without Ollama. See [macOS setup and exact model transfer](docs/MAC_SETUP.md).

## Repository map

| Area | Location |
| --- | --- |
| Application and primary investigation workspace | app.py, investigator_ui.py |
| Retrieval and LLM examination | ai_assistant/ |
| Evidence intake, custody and parsers | vault/, ingestors/ |
| Verification and relationship analysis | verify/, graphs/ |
| Reporting and standalone replay | reports/, replay_bundle.py |
| Reproducible experiments and model training | benchmark/, training/ |
| Regression and research tests | tests/ |
| Synthetic demonstration evidence | datasets/ |
| Guides and retained research protocols | docs/ |

The [dataset catalog](datasets/README.md) covers quick communications, system and network activity, a coherent mixed case, conflicting receipts and a larger multi-source case.

## Research results and limitations

In seven synthetic development questions, the matched retrieval F1 was 56.60% for keyword retrieval, 60.78% for the previous Gemma workflow, and 58.82% for the bounded workflow. The bounded workflow retrieved a previously missed Zeek record and produced more complete summaries, with lower aggregate retrieval F1. Both QLoRA adapters remain research artifacts. Independent expert validation is pending. Read [results](docs/RESEARCH_RESULTS.md), [LLM methodology](docs/LLM_METHODOLOGY.md), and [security and limitations](docs/SECURITY_AND_LIMITATIONS.md).

Project development included AI-assisted implementation and documentation. Git history and the archived checkpoint retain the original contribution records.
