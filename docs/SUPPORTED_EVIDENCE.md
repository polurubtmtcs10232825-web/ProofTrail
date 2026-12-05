# Supported evidence

| Profile | Format and key settings |
| --- | --- |
| CDR | Call CSV with timestamp, caller, receiver and duration, plus a stable call ID when available |
| UPI | INR payment CSV with timestamp, sender, receiver, amount, status, transaction ID and optional note |
| CHAT, SYSLOG | Parser-specific chat or system CSV with timestamp and source fields |
| WHATSAPP | Bracketed UTF-8 export, explicit date order and IANA timezone |
| JSON, JSONL | Application records with timestamp, event_type and message plus optional user and ip |
| AUTH_SYSLOG | RFC 5424 version 1 security or authorization lines with explicit timestamp and NIL structured data |
| OTRF_WINDOWS | The versioned OTRF Windows JSONL profile |
| ZEEK_CONN | TCP or UDP conn JSONL with exact epoch time, connection UID and endpoints |
| EML | A bounded plain-text email or supported MIME plain-text body with explicit Date offset |

The example evidence and exact expected recipes are in [the dataset inventory](../datasets/inventory.json). A declared email address or Date is a source statement. CDR contains call metadata. Zeek describes connections and metadata without packet payloads. CSV locators are logical rows and may span physical lines. Native profiles retain byte or structural locators. See [external dataset provenance](EXTERNAL_DATASETS.md) for acquisition guidance and redistribution restrictions.
