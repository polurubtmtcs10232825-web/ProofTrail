# ProofTrail 2.0 research gap and contribution

## Literature audit

The proposed VGAER name should be treated as a working methodology, not a novelty claim. Relevant primary sources overlap substantially:

| Work | Verified contribution | Overlap with ProofTrail |
|---|---|---|
| GenDFIR, arXiv:2409.02572 | RAG/LLM assistance for cyber timeline analysis on controlled synthetic data ([paper](https://arxiv.org/abs/2409.02572)) | timeline enrichment and retrieval; ProofTrail adds signed provenance/replay but must prove better investigation outcomes |
| DFIR-Metric, arXiv:2505.19973 | 700 expert-reviewed knowledge questions, 150 CTF tasks, and 500 NIST CFTT cases plus Task Understanding Score ([paper](https://arxiv.org/abs/2505.19973)) | evaluation and forensic task coverage; it is a benchmark competitor, not evidence of a new reasoning algorithm |
| GraphRAG, Microsoft Research | graph-based indexing/community summaries for global sensemaking ([project](https://github.com/microsoft/graphrag)) | graph retrieval and multi-hop context; ProofTrail must distinguish source-bound verifier feedback from graph summarization |
| Self-RAG, ICLR 2024 | learned retrieval/reflection tokens to retrieve and critique generations ([paper](https://arxiv.org/abs/2310.11511)) | adaptive retrieval and self-critique; VGAER must not claim adaptive retrieval as novel alone |
| Corrective RAG, arXiv:2401.15884 | retrieval-quality grading and corrective actions, including web search when retrieval is poor ([paper](https://arxiv.org/abs/2401.15884)) | retrieval correction; ProofTrail's closed evidence boundary and verifier are the differentiators to test |
| Toolformer, NeurIPS 2023 | learning when/how to call tools from demonstrations ([paper](https://arxiv.org/abs/2302.04761)) | tool-augmented investigation; ProofTrail currently uses examiner-approved tools rather than learned tool use |
| Holmes | the verified result found is a linguistic-competence benchmark, not a forensic-aware model ([paper](https://arxiv.org/abs/2404.18923)) | do not cite it as forensic work; the “Holmes forensic-aware LM” premise remains unverified in this audit |

Searches did not establish a primary source for a distinct “ForensicLLM” or “Holmes forensic-aware language model” matching the request. Those names remain unresolved rather than cited as facts. No publication review supports “first” or “novel” claims.

## Research gap

ProofTrail already has bounded retrieval, temporal/relationship leads, structured propositions, deterministic verification, and replay. The missing scientific element is a measured feedback policy that chooses the next evidence action based on verifier outcomes and explicit unresolved evidence requirements, while preserving the original investigative objective and abstaining when requirements remain unsatisfied.

## One primary contribution: verifier-directed evidence acquisition (VDEA)

Use VDEA as the testable contribution; VGAER can remain the system name. At each bounded round:

1. Convert the objective into one or more explicit hypotheses, required evidence predicates, contradiction predicates, and stop/abstain conditions.
2. Retrieve a source-bound packet and submit typed claims to the existing verifier.
3. Convert verifier output into a state: supported predicates, contradicted predicates, unresolved predicates, and missing source roles.
4. Score only permitted next actions: retrieve missing source role, expand a temporal/relationship neighborhood, inspect a contradiction peer, refine a claim without changing its proposition, or abstain.
5. Execute one action, append an immutable action trace, and stop at a fixed call/record/time budget.
6. Emit a proof only for a claim whose dependencies replay successfully; otherwise emit insufficient evidence with the unresolved predicates.

The crucial research test is not whether more calls produce longer reports. It is whether verifier-directed actions improve verified-finding recall, citation completeness, contradiction handling, and proof replay without increasing unsupported conclusions or merely increasing abstention.

## Hypotheses and limitations

H1: VDEA improves verified-finding recall over ordinary bounded RAG at fixed evidence and call budgets. H2: contradiction-directed actions reduce unsupported conclusions on injected-conflict cases. H3: VDEA improves proof-backed citation completeness without reducing appropriate abstention. H4: gains persist across held-out scenarios and source types.

This is an extension hypothesis, not a proven algorithm. Its components overlap with Self-RAG, Corrective RAG, GraphRAG, tool use, and neuro-symbolic systems. The defensible novelty claim is narrower: a closed-world, source-reconstructed, deterministic-verifier feedback policy evaluated on forensic claims with independent proof replay. That claim still requires literature review and experiments.

## Evaluation design

Compare deterministic-only, base Gemma ordinary RAG, base Gemma plus VDEA, fine-tuned model ordinary RAG, and fine-tuned model plus VDEA. Keep local-model comparisons separate from whole-system comparisons. Use paired frozen cases with scenario/entity/source/template-disjoint train, development, and test partitions. Reserve final test inputs before tuning.

Report retrieval precision/recall/F1, structured validity, claim accuracy, temporal and contradiction accuracy, appropriate/incorrect abstention, unsupported-conclusion rate, citation precision/completeness, verified-finding precision/recall, replay success, completeness, latency, peak memory, tokens, and cost. Use bootstrap confidence intervals or paired randomization tests and independent expert review with inter-rater agreement where feasible. Ablate fine-tuning, semantic retrieval, graph expansion, adaptive action choice, contradiction direction, and verifier feedback.

## Dataset policy

Use synthetic ProofTrail cases for engineering, then separately licensed public sources only after checking license, privacy, redistribution, provenance and ground truth. Candidate inventories already document OTRF, NIST CFReDS, Digital Corpora and LANL considerations in `docs/EXTERNAL_DATASETS.md`; do not train on OTRF merely because it is downloadable. Preserve source bytes and locators, do not fabricate labels, and keep reserved test cases private.
