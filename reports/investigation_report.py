"""Evidence-scoped report for question-first investigation."""
from collections import defaultdict
import json

from reports.gated_report import literal
from ai_assistant.investigator import PATTERN_LABELS, describe


def render(case, result, inventory, findings):
    lines=["# ProofTrail investigation report","",f"Case UUID {literal(case)}","",
           "## Investigation objective","",literal(result["question"]),"",
           "## Executive summary","",
           f"Reviewed {result['coverage']['retrieved']} selected observations. "
           f"{len(findings)} exact findings passed independent replay.",""]
    for item in result.get("summary", []):
        lines.append("- "+literal(f"{result['summary_origin']}: {item['text']} [{', '.join(item['refs'])}]"))
    lines.extend(["","## Method and evidence coverage","",
                  "Bounded hybrid ranking and related-record expansion; local model examination when available; "
                  "independent replay for examiner-approved typed candidates.",""])
    coverage = result["coverage"]
    for key,label in (("total","Case records"),("searched","Searched"),("retrieved","Selected"),
                      ("submitted_to_synthesis","Supplied to model"),("examined_model","Accepted packet coverage"),
                      ("omitted_from_model","Outside model input"),("packets","Evidence packets")):
        if key in coverage:
            lines.append(f"- {label}: {coverage[key]}")
    for source,total in sorted(coverage["sources"].items()):
        n = coverage.get("examined_sources", {}).get(source,0)
        lines.append("- "+literal(f"{source}: {total} available, {n} in accepted packets"))
    if coverage.get("truncated_fields"):
        lines.append("- Model excerpts were shortened. Exact source locators appear below.")
    if coverage.get("flagged_fields"):
        lines.append("- Instruction-like excerpts were held out of model input. Original sources were preserved.")
    if result["plan"].get("ambiguity"):
        lines.append("- Objective ambiguity: "+literal(result["plan"]["ambiguity"]))
    lines.extend(["","## Evidence inventory",""])
    for item in inventory:
        lines.append("- "+literal(f"{item['filename']} | {item['ingestion']}"))
    chron=sorted(result["aliases"].items(),key=lambda item:(item[1]["utc"],item[0]))
    lines.extend(["","## Recorded chronology","",
                  "Ordered by recorded UTC start. Equal or overlapping intervals do not establish strict chronology.",""])
    for alias,row in chron:
        lines.append("- "+literal(f"{alias} {row['utc']} ({row['precision']}) {row['source']} {row['event_type']}"))
    grouped=defaultdict(list)
    for alias,row in chron:
        grouped[row["source"]].append((alias,row))
    lines.extend(["","## Source observations, relationships and activity",""])
    for kind,rows in sorted(grouped.items()):
        lines.append("### "+literal(kind))
        for alias,row in rows:
            text = row["text"]
            if len(text) > 280:
                text = text[:280] + " [source excerpt shortened]"
            detail = f" | {text}" if text else ""
            lines.append("- "+literal(f"{alias} | {row['actor'] or '—'} → {row['target'] or '—'} | "
                                      f"{row['event_type']}{detail}"))
    for section,title in (("observations","LLM observation summaries"),("interpretations","LLM interpretations"),
                          ("leads","LLM investigative leads")):
        if result["analysis"][section]:
            lines.extend(["","## "+title+" — examiner review required",""])
            for entry in result["analysis"][section]:
                lines.append("- "+literal(entry["text"]+" ["+", ".join(entry["refs"])+"]"))
    lines.extend(["","## Deterministic investigative leads",""])
    lines.extend("- "+literal(PATTERN_LABELS.get(row["kind"], row["kind"])+" — "+", ".join(row["refs"])) for row in result["deterministic_leads"])
    if not result["deterministic_leads"]:
        lines.append("No bounded pattern detected among selected records.")
    lines.extend(["","## Replay-backed verified findings",""])
    for finding in findings:
        lines.append("- "+literal(describe(finding["claim"],result["aliases"])))
        lines.append("- A signed proof reference is listed in the appendix.")
    if not findings:
        lines.append("No current finding passed the report replay gate.")
    lines.extend(["","## Candidate checks and contradictory observations",""])
    for item in result["conflicts"]:
        lines.append("- "+literal(item["note"]+" ["+", ".join(item["refs"])+"]"))
    for item in result["candidates"]:
        lines.append("- "+literal(item["verdict"]+" — "+describe(item["claim"],result["aliases"])))
        for node in item["nodes"].values():
            for record in node["records"]:
                ref=record["reference"]
                if "contradiction" in record["roles"]:
                    lines.append("- "+literal(f"Contradictory observation {ref['evidence_id']} record {ref['logical_record']} event {ref['event_id']}"))
    lines.extend(["","## Missing information and limitations","",
                  "Selection is bounded. A citation links an interpretation to records and does not establish truth. "
                  "The admitted case evidence does not establish authenticity, intent, identity or causation.",""])
    lines.extend("- "+literal(v) for v in result["limitations"]+result["failures"]+result["rejected"])
    lines.extend(["","## Follow-up investigation questions",""])
    lines.extend("- "+literal(v) for v in result["questions"])
    if not result["questions"]:
        lines.append("Review original records and clarify the objective if the selected evidence is inconclusive.")
    lines.extend(["","## Appendix: exact source citations and proof references",""])
    for finding in findings:
        lines.append("- Typed claim: "+literal(json.dumps(finding["claim"],sort_keys=True)))
        lines.append("- Proof manifest SHA-256 "+literal(finding["digest"]))
    for item in inventory:
        lines.append("- "+literal(f"{item['filename']} | acquisition {item['evidence_id']} | SHA-256 {item['sha256']}"))
    for lead in result["deterministic_leads"]:
        lines.append("- "+literal(f"{lead['kind']} | {', '.join(lead['refs'])}"))

    for alias,row in chron:
        lines.append("- "+literal(f"{alias} | {row['file']} | acquisition {row['acquisition']} | {row['locator']} | "
                                  f"event {row['event_id']} | parser {row['parser']} | SHA-256 {row['digest']}"))
    return "\n".join(lines)
