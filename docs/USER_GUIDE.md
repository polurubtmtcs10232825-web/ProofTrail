# User guide

1. Copy the sample configuration to .streamlit/secrets.toml in the working project and set a unique passphrase. Keep it private. ProofTrail creates the local signing identity on first use. Set PROOFTRAIL_DATA_DIR to a separate per-installation data directory before launch.
2. Launch Streamlit on the loopback address. Create a case in the sidebar. In **Event timeline**, explicitly select the evidence profile and register each source. Batch files only when they share a profile. Enter the source timezone when the profile requires it.
3. Enter and authorize a question in **AI Forensic Investigator**. Review coverage, recorded chronology, source links and contradictions. Use the evidence-reference selector to inspect original record details, then ask a follow-up in the same case.
4. Inspect automatically checked claims and approve only those relevant to the question. Export the proof bundle, report PDF or Markdown. Keep public trust inputs independently reachable for replay.
5. With Ollama unavailable, the workspace still exposes selected records and deterministic leads and the manual tools remain available.

Use the [dataset catalog](../datasets/README.md) for synthetic evidence and keep the reference answers outside case uploads.
