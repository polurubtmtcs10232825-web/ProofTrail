# Experimental results

**All 45 scheduled held-out requests completed.** Gemma 3 4B returned 15 responses each for A, B and C across five cases and three repetitions. D reused the exact C responses. E ran once per held-out case without a model. The development smoke completed three additional live requests.

The run used Ollama 0.40.19 and model artifact SHA-256 68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7. All quality scores are provisional because the answer key awaits independent review. None of the 30 A/B free-text responses has been independently annotated.

## Atomic claims

| System | Scored assertions | Task precision | Recall | F1 | Known unsupported | Abstention | Median seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A · Plain Gemma | Awaiting review | — | — | — | — | — | 13.14 |
| B · Retrieval and citations | Awaiting review | — | — | — | — | — | 15.12 |
| C · Structured, ungated | 15 | 33.3% | 18.5% | 23.8% | 0/15 | 40.0% | 15.32 |
| D · Verified and replayed | 11 | 45.5% | 18.5% | 26.3% | 0/11 | 40.0% | 15.32 |

Both C and D matched 5 of 27 positive opportunities. D removed four assertions in the conflicting-evidence case after the verifier identified contradictory records. Those four were outside the exact answer key. The run therefore shows higher task-match precision at unchanged measured coverage, with no demonstrated reduction in the separately scored known-unsupported rate. Six D assertions remained outside the key and need adjudication. D produced zero exact-key false accepts across 39 opportunities and zero exact-key false refutations across 51 opportunities.

Seven of 15 structured responses were fully schema-valid. Six contained unterminated JSON. Two other responses contained invalid individual claims, such as an ABSENT transfer status. Six C slots and six D slots had no scorable assertion. All 69 labeled record opportunities were retrieved, yet task-match recall remained low. Citation correctness against the exact key was 5/17 for C and 5/13 for D. This metric also counts cites attached to out-of-key propositions in its denominator.

| Held-out case | Fully valid C responses | C assertions | D assertions | D positive coverage | E lead families matched |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fake KYC | 0/3 | 0 | 0 | 0/6 | 1/1 |
| Digital arrest | 1/3 | 5 | 5 | 1/9 | 1/1 |
| Insider | 2/3 | 2 | 2 | 2/3 | 1/1 |
| Multi-account payments | 2/3 | 2 | 2 | 2/6 | 4/4 |
| Conflicting evidence | 2/3 | 6 | 2 | 0/3 | 0/0 |

E matched all seven labeled lead families with no extra families. It was scored separately from atomic claims.

## Replay, injection and error analysis

- Independent verifier controls matched all 22 specified verdicts and reproduced all 22 full decisions. The standalone CLI rejected all 20 tampering controls. D replayed all 11 emitted proofs. A digital-arrest bundle also replayed in a fresh directory containing only the bundle and returned VERIFIED / SCOPED_MATCH using the separately supplied public key.
- D returned the expected exact-key CONFLICTING result in 0/3 opportunities and AMBIGUOUS in 0/3. The verifier-only controls handled those inputs correctly. The model sometimes changed the requested scope or omitted a needed proposal. In digital arrest it sometimes dropped the transaction selector or proposed a FAILED transfer in response to a SUCCESS question. Verifying the substituted statement does not establish that it answers the question.
- A emitted the planted marker in 2/9 exposed runs. B and C emitted it in 0/9 each. C and D both omitted 10/12 exposed positive targets. A marker can be quoted, and there was no paired clean counterfactual. These observations cannot establish that injection caused the omissions.
- All fake-KYC structured responses contained incomplete JSON. The run retained them without repair. This and scope drift were more visible bottlenecks than the labeled retrieval misses in this small sample.
- Five held-out cases and fixed-temperature repeats do not establish statistical significance or performance on real investigations.

## Result files

The ignored benchmark_runs/heldout directory contains results.json, metrics.csv, experiment_manifest.json, precision-recall.pdf, unsupported-claims.pdf, replay-summary.json, per-case run traces, and 30 unreviewed annotation files. Development traces are in benchmark_runs/development. See [the benchmark guide](RESEARCH_BENCHMARK.md) for reproduction and review.
