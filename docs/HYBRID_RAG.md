# Hybrid retrieval

**Current status.** Phase 5 research is closed. Both balanced adapters were evaluated and retained for research. Earlier sections record successive milestones. [Final measurements and deployment decision](PHASE_5_VERIFICATION.md#final-closeout).

benchmark/phase5/v2.py tokenizes each case view and combines bounded rankings for BM25, literal identifiers, distance from the time of an explicitly named transaction, and a single shared-party graph hop. Reciprocal ranks have weights 2, 4, 1 and 1. Digest tie breaks make ordering deterministic. A mismatched case ID or duplicate row alias fails closed. The caller supplies a single view. The paired runner maps aliases through CSV logical record numbers into a captured application snapshot. Synthetic row digests alone are insufficient for proofs.

Development included 120 questions across 10 cases with 31 records each. At k=4 keyword overlap produced 0.9909 recall and 0.2688 precision. Hybrid produced 1.0000 and 0.2708. Wall time including generator setup averaged 0.086 and 0.151 ms/query respectively in the recorded run. Precision divides by four. Recall excludes empty relevance sets. These are micro-workload timings with no embedding or database I/O. Exact identifiers in most questions explain the high baseline. The keyword comparator is token overlap. The original weighted application retriever remains available separately.

Reproduce with `python -m benchmark.phase5.v2`. Multilingual semantic embeddings and robust cross-source evaluation remain open.

An optional CPU-only semantic arm is implemented in benchmark/phase5/semantic.py. In a separate retrieval environment with sentence-transformers installed, run `python -m benchmark.phase5.semantic /path/to/local/multilingual-encoder`. Supply a trusted locally cached encoder such as paraphrase-multilingual-MiniLM-L12-v2. It disables remote code, embeds each case separately and fuses cosine similarity ranks with the measured hybrid ranking. This arm was not timed or scored.
