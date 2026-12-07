# ProofTrail 2.0 external forensic case plan

Synthetic cases establish pipeline behavior only. The next evaluation must use a permitted staged/public forensic scenario and distinguish genuine collected records, staged investigations, and synthetic fixtures.

| Candidate | Provenance/licensing status | Formats/compatibility | Ground truth and role | Mac suitability |
|---|---|---|---|---|
| NIST CFReDS/CFTT collections | Official NIST program; collection-specific terms and embedded artifacts require review before acquisition | disk/memory/forensic artifacts; likely requires image extraction and new locator adapters | some tool-testing reference answers; candidate external evaluation, not automatic labels | selective small artifact/case only; full images are storage/time heavy |
| Digital Corpora M57 Patents | staged scenario; Digital Corpora terms and embedded third-party rights must be checked | disk, memory, network and scenario files; existing native adapters are insufficient for images | scenario narrative/artefacts provide partial reference; requires independently reviewed claim set | only a selected extracted subset; avoid full image on 16 GB/97 GiB machine |
| OTRF Security Datasets | repository/documentation licensing is not enough to establish dataset-specific training permission | JSON/event archives; existing narrow Windows Event profile accepted the exposed 120-record case | labels are attack/test context, not independent truth for every forensic claim | small selected files are feasible; no training and no blind final use without permission |
| Public Zeek/log corpora | source-specific license/privacy review required | text/JSON/CSV logs; existing Zeek/syslog profiles are closest compatibility | often weak claim-level ground truth; use only with authored/independently checked assertions | small bounded extracts feasible |

For every selected case, create a manifest with exact source/version/URL, license and training permissions, privacy/restrictions, download size, hashes, original format, parser/profile, timestamp semantics, available ground truth, required extraction tools, claim types, and intended partition. Do not download large datasets during closeout.

## Examiner-controlled selection

An examiner, not the implementation agent, selects the final scenario, freezes source bytes and answer assertions, records provenance, and keeps the answer key unavailable during development/training. A second reviewer should check the claim set and alternative valid support sets. If unavailable, label the result author-reviewed preliminary and do not claim independent validation.

The 120-record OTRF case already inspected by ProofTrail is exposed development compatibility evidence. It must not be treated as a blind final evaluation or as live criminal-investigation evidence. Restricted evidence must never be sent to external APIs.

## Required claim extensions

Before external evaluation, confirm support for source-native locators, timestamp uncertainty/clock semantics, duplicate observations, contradictory statuses, multi-hop entity links, missing-evidence predicates, alternative hypotheses, unsupported causation/intent abstention, and independent proof replay. A dataset is unsuitable if its apparent label cannot be reconstructed from preserved bytes and documented provenance.
