# External datasets and conversion record

## External validation result

The original OpenSSH 2k sample and upstream LICENSE were downloaded into benchmark_runs/demo_external/loghub. This is a sample of a real lab server log, with account strings, hosts and peer addresses. Keep the evidence and line audit local. Upstream allows academic/research use, requests the repository link and paper citation, and requires the license notice with copies. Cite Jieming Zhu et al., *Loghub*, ISSRE 2023; the project also requests Zhihan Jiang et al., ISSTA 2024, for research use. The synthetic classroom ZIP contains no external log records. [Loghub](https://github.com/logpai/loghub) · [OpenSSH origin](https://github.com/logpai/loghub/blob/dd61d0952749ee7963bde24220d1be5ede023033/OpenSSH/README.md) · [License](https://github.com/logpai/loghub/blob/dd61d0952749ee7963bde24220d1be5ede023033/LICENSE)

| Preserved file | SHA-256 |
|---|---|
| OpenSSH_2k.log, 225216 bytes | 1e4912727fa88245113d41b16a0cd25ceadba7f931e1c406542885b91254264f |
| LICENSE | 9ffa6ae259833cdc6e7ed8a0219fec72ef6455fb457b3c44096cb1ac1f0696d4 |

All 2,000 records lacked year and UTC offset. Of these, 630 also matched a supported authentication message with an account and peer address. The converter emitted zero eligible application observations and a header-only SYSLOG CSV. No local timezone, ingestion date or network identity was supplied to complete the records.

**Real-log chronology exercise.** Inspect raw lines 2 and 6. In the same displayed Dec 10 host and sshd PID context, the invalid-account message carries 06:55:46 and the failed-password message carries 06:55:48. The second printed clock reading is two seconds later. This is a source-local observation conditional on the shared clock context. The data cannot place either event on an absolute UTC timeline or establish an offender identity. There is no application TIME_ORDER verdict or external accuracy estimate for this pair.

~~~powershell
$py = '..\phase1a-verification\Scripts\python.exe'
$d = 'benchmark_runs\demo_external\loghub'
$rev = 'dd61d0952749ee7963bde24220d1be5ede023033'
New-Item -ItemType Directory -Force $d | Out-Null
# Only initial acquisition needs internet.
foreach ($f in 'LICENSE','OpenSSH/OpenSSH_2k.log') {
    $dest = Join-Path $d (Split-Path $f -Leaf)
    if (!(Test-Path -LiteralPath $dest)) {
        Invoke-WebRequest "https://raw.githubusercontent.com/logpai/loghub/$rev/$f" -OutFile $dest
    }
}
if ((Get-FileHash "$d/OpenSSH_2k.log").Hash -ne '1e4912727fa88245113d41b16a0cd25ceadba7f931e1c406542885b91254264f') { throw 'Unexpected original bytes' }
& $py -m benchmark.convert_ssh "$d/OpenSSH_2k.log" "$d/derived"
(Get-Content "$d/OpenSSH_2k.log" -TotalCount 6)[1,5]
~~~

The offline converter supports one narrow sshd grammar. An eligible record needs a full ISO date and time to seconds with an explicit offset, an explicit account token, and a numeric peer IP in an accepted/failed-password or invalid-user message. SYSLOG.user represents the account mentioned. Event type preserves the authentication outcome wording. Description retains the message. Host, PID, original clock, one-based physical line, zero-based byte offset, length and line hash are recorded where available in conversion.json. Unrecognized or incomplete lines retain their locator and rejection reason. The derived CSV includes raw-line and source-digest columns. The accepted conversion path is tested using a fictional offset-bearing fixture. For converted data, application proofs reconstruct the **derived CSV**. Independent validation of raw-log transformation additionally requires the original, sidecar and converter.

## Other official sources considered

| Source | Origin, terms, privacy and compatibility decision |
|---|---|
| [Logparser](https://github.com/logpai/logparser) | Research toolkit for extracting message templates. A template ID does not supply a missing year, timezone or account. No toolkit code or data redistributed; follow the individual component license and citation guidance if adopted. |
| [IBM AML-Data](https://github.com/IBM/AML-Data) | Simulated bank and merchant activity in a multi-agent world. The repository states Apache-2.0 for code and CDLA-Sharing-1.0 for data. Sending and receiving amounts/currencies and payment format cannot be silently mapped to the INR UPI contract. No conversion or downloads. |
| [NIST CFReDS portal](https://cfreds.nist.gov/) | Documented simulated forensic evidence and contributed collections. Check attribution, distribution terms and potentially sensitive embedded artifacts for the selected image and provider. Disk and memory images need an extractor with traceable locators. No image acquired. [NIST program](https://www.nist.gov/programs-projects/computer-forensic-reference-data-sets) |
| [M57 Patents](https://digitalcorpora.org/corpora/scenarios/m57-patents-scenario/) | Staged company scenario with disk, memory and network artifacts. Original scenario material generally carries CC0; embedded third-party material may retain rights. No images or protected instructor solutions acquired. [Terms](https://digitalcorpora.org/about-digitalcorpora/terms-of-use/) |
| [LANL enterprise events](https://csr.lanl.gov/data/cyber1/) | De-identified enterprise authentication, process, DNS and flow events over 58 days. Time uses a relative one-second epoch. Identifiers are linkable within the corpus. Publisher requests citation of A. D. Kent, *Cybersecurity Data Sources for Dynamic Network Research*, 2015. No UTC anchor or general redistribution permission assumed. No download. |

## Phase 6A native authentication compatibility

The preserved official OpenSSH 2k sample was checked directly against AUTH_SYSLOG. The unchanged original was 225,216 bytes and 2,000 lines with SHA-256 1e4912727fa88245113d41b16a0cd25ceadba7f931e1c406542885b91254264f. The adapter rejected it because its format is legacy syslog with no year or UTC offset, rather than offset-bearing RFC 5424. No native observations or real-log proof were produced. The compatible authentication replay fixture is synthetic. No personal OS event logs were collected. [Pinned Loghub sample](https://github.com/logpai/loghub/tree/dd61d0952749ee7963bde24220d1be5ede023033/OpenSSH) · [Logparser](https://github.com/logpai/logparser) · [CFReDS project](https://www.nist.gov/programs-projects/computer-forensic-reference-data-sets)

## Phase 6B pinned OTRF acquisition

Local development used OTRF/Security-Datasets revision d9d40ef123d2c87d5d3df28c96bcab4f0faccc87. The project credits Roberto and Jose Rodriguez. The README describes GPL-3.0 while the pinned LICENSE is MIT for software and documentation. No dataset-specific license for the selected artifact was confirmed. Only local development copies were retained, with the upstream license. No event text, host identities, raw archive or extracted evidence was staged for distribution. Event messages can include identifiers, command strings and sensitive-looking content. They were processed as inert data. [Pinned project](https://github.com/OTRF/Security-Datasets/tree/d9d40ef123d2c87d5d3df28c96bcab4f0faccc87) · [License](https://github.com/OTRF/Security-Datasets/blob/d9d40ef123d2c87d5d3df28c96bcab4f0faccc87/LICENSE)

The inspected AWS honeybucket archive has a CSV member. The 714-byte Linux sh_arp_cache.zip has one 1,884-byte Linux audit-text member, with 12 lines belonging to two audit serials at the same printed timestamp. It is neither JSON nor a journal export. Their contents were not used to infer a strict sequence. No authorized Linux journal environment was established or private system activity collected.

The Windows archive path at that revision is datasets/atomic/windows/credential_access/host/psh_windows_vault_web_credentials.zip. Its SHA-256 is 09a374a4d434654025b844a721809ba7f6a21afa87e6d07a8168cb31e154228b. The sole member psh_windows_vault_web_credentials_2020-10-2819191483.json is 213,899 bytes, SHA-256 95f0a18248da7f1be5f81012dfb8a43ef521d10da6624ed85d177cb7ec068002. Both remain under benchmark_runs/graph6b-external, with the archive named windows.zip. Directory inspection preceded bounded extraction to a fixed local name. The original JSONL member is the registered acquisition boundary. The replay binds member bytes; the external archive hash documents its container.

The otrf-winevent-v1 profile accepts JSON lines with integer EventID and string TimeCreated, Channel, SourceName, Hostname and Message. It maps the absolute TimeCreated value to the observation clock. It does not substitute collector @timestamp or provider payload UtcTime. The normalized view retains selected metadata and the message; full original fields and line byte spans remain available through the acquisition. The existing native limits and duplicate-key checks apply. Coverage was 120/120 accepted and zero rejected. Records 1 and 2 had creation times 2020-10-28T07:19:03.511Z and 2020-10-28T07:19:09.046Z. The independently replayed sequence was VERIFIED. This is reconstruction of two recorded creation times with no independent attack labels or accuracy estimate.

    python -m benchmark.graph_external
