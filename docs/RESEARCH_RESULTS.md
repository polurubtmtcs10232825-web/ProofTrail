# Research results

## Development comparisons

The seven-question matched-cap comparison measured retrieval F1 of 56.60% for keyword, 60.78% for checkpoint Gemma and 58.82% for bounded Gemma. Relevant selections were 15/21, 31/70 and 30/70 against 32 labelled opportunities. The new workflow increased completed cited summaries and recovered the omitted Zeek record, while aggregate F1 and citation precision declined. The 128-record Cedar run supplied 36 records and recovered all five labelled records. Gemma still misstated the chronology of background tasks.

The nine-question author-reviewed preliminary comparison measured F1 of 57.14% for AI-only and 80% for both deterministic-only and combined. Adding AI demonstrated no aggregate improvement in that experiment. The combined timing reused captured model responses and excluded their original generation.

The constrained adapter evaluation reported selection F1 of 0.000, 0.333 and 0.338 for base, authored and teacher-assisted arms over 66 examples. These experiments differ in data and evaluation protocols. Keep their measurements separate. The production model remains base Gemma. See [the experiment inventory](RESEARCH_EXPERIMENT_INVENTORY.json) for configurations, raw counts, negative outcomes and source commands.

Independent expert validation remains pending. Historical metrics and original phase documentation reside in the verified private checkpoint. No final reserved inference was performed during release preparation.
