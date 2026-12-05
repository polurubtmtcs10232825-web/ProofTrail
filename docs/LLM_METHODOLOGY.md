# LLM methodology

Production uses the local Ollama tag gemma3:4b. The question-first workflow ranks source-bound observations, reserves relevant source coverage and sends bounded packets to Gemma. Default limits are three packets, twelve records per packet, 36 records total and six model calls. It uses temperature 0, seed 42, a 12,288-token context and a 150-second model scheduling budget.

Summary statements carry record references. A complete-response check allows one bounded repair, followed by a deterministic coverage view where needed. Prior answers and evidence excerpts are untrusted inputs. Instruction-like excerpts detected by the local heuristic remain inspectable in original evidence. Gemma cannot execute tools. Citations and sentence checks do not establish factual correctness.

Training code retains the authored and teacher-assisted QLoRA protocols against google/gemma-3-4b-it revision 093f9f388b31de276ce2de164bdc2081324b9767. Both adapters remain private research artifacts. [Measured results](RESEARCH_RESULTS.md).
