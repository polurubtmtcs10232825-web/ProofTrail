# Synthetic demonstration datasets

All activity and accounts are fictional. Network addresses use documentation ranges. Upload only files inside one case's evidence directory. Reference labels are engineering answers kept in reference/ and excluded from evidence input. These cases are separate from protected research evaluation.

| Case | Evidence files | Observations | Purpose |
| --- | ---: | ---: | --- |
| quick-dispatch | 4 | 28 | Calls, chat, email and a recorded parts payment |
| systems-inspection | 4 | 44 | Authentication, application, system and Zeek records |
| mixed-depot | 8 | 144 | One depot release with independent background records |
| disputed-receipt | 4 | 22 | Conflicting statuses, a duplicate, overlap and instruction-like text |
| extended-depot | 8 | 360 | One larger depot investigation across eight profiles |

See [inventory.json](inventory.json) for source profiles, record counts, exact source digests and parser settings. Select the profile listed for each upload. Only receipt.txt requires DMY and UTC. Source rows for CSV include the header in logical row numbering. Native locators refer to source lines or EML.

From a repository root with the runtime environment active:

    python -m benchmark.release_datasets --output path/to/new-collection
    python -m benchmark.release_datasets --validate

The validation command verifies deterministic bytes, signed registration and actual ingestion. Dataset labels do not measure LLM accuracy. SHA256SUMS.txt lists evidence, labels and inventory digests.
