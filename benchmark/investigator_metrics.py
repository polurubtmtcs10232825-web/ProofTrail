"""Summarize matched development captures and apply the final prose display checks."""
import argparse
from collections import Counter
import json
from pathlib import Path

from ai_assistant.investigator import complete_sentence, reconcile_narrative


def rates(count):
    tp, selected, reference = (count[key] for key in ("relevant","presented","reference"))
    return dict(count, precision=round(tp/selected,6) if selected else None,
                recall=round(tp/reference,6) if reference else None,
                f1=round(2*tp/(selected+reference),6) if selected+reference else None)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def summarize(case, data, *, improved):
    result = data["result"]
    if improved:
        # These checks do not change model prompts, candidates, replay outcomes or ranked records.
        reconcile_narrative(result)
    rows = result["aliases"]
    def locator(row):
        location = row["locator"]
        logical = location.get("logical_record", location.get("first_line", 1))
        return row["file"], logical
    evidence = {ref: locator(row) for ref,row in rows.items()}
    by_id = {row["event_id"]: (row["digest"], *locator(row)) for row in rows.values()}
    expected = {tuple(item) for item in data["retrieved"]["missed"]}
    expected.update(at for at in evidence.values() if list(at) not in data["retrieved"]["irrelevant"])
    reviewed = [item for group in result["analysis"].values() for item in group]
    if improved and result["synthesis_ok"]:
        reviewed += result["summary"]
    used = {evidence[ref] for item in reviewed for ref in item["refs"]}
    def normalize(value):
        if isinstance(value, list):
            return [normalize(part) for part in value]
        if isinstance(value, dict):
            return {key:normalize(val) for key,val in value.items()}
        if isinstance(value, str) and value in by_id:
            return (by_id[value][0], by_id[value][2])
        return value

    expected_edges = {tuple(item) for item in data["expected_order"]}
    roots = [item for item in result["candidates"] if item["verdict"] == "VERIFIED"]
    findings = set()
    edges = set()

    def record_order(claim):
        kind = claim["type"]
        if kind == "TIME_ORDER":
            chain = [claim["first_event_id"], claim["second_event_id"]]
        elif kind == "CALL_BEFORE":
            chain = [claim["event_id"], claim["anchor_event_id"]]
        elif kind == "EVENT_SEQUENCE":
            chain = claim["event_ids"]
        else:
            chain = []
        for a,b in zip(chain,chain[1:]):
            if a in by_id and b in by_id:
                edges.add((*by_id[a][1:], *by_id[b][1:]))

    for root,status in zip(roots,data["replays"]):
        if status != "VERIFIED":
            continue
        findings.add(json.dumps(normalize(root["claim"]),sort_keys=True))
        for node in root["nodes"].values():
            if node["status"] == "VERIFIED":
                record_order(node["claim"])

    overview = result["overview"]
    return dict(case=case,retrieval=rates({k:data["retrieved"][k] for k in ("relevant","presented","reference")}),
                citations=rates(dict(relevant=len(used & expected),presented=len(used),reference=len(expected))),
                chronology_check=dict(matched=len(edges & expected_edges),expected=len(expected_edges),
                                      checked_adjacent=len(edges)),
                complete_model_summary=(result["synthesis_ok"] if improved else complete_sentence(overview)),
                displayed_overview=overview,
                stage_failures=result["failures"], rejected_entries=result["rejected"],
                conflict_groups=len(result["conflicts"]), deterministic_leads=len(result["deterministic_leads"]),
                candidate_verdicts=dict(Counter(item["verdict"] for item in result["candidates"])),
                coverage=result["coverage"], inference_seconds=result["seconds"],
                including_proof_seconds=data["seconds"], replay_executions=data["replays"].count("VERIFIED"),
                normalized_verified_findings=sorted(findings))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    args = parser.parse_args()
    report = {"retrieval_cap":18,"cases":{},"note":"Engineering relevance labels, not factual correctness scores."}
    for folder in sorted(path for path in args.folder.iterdir() if path.is_dir()):
        modes = {}
        for arm in ("baseline","matched","expanded"):
            if (folder/f"{arm}.json").exists():
                modes[arm] = summarize(folder.name,read(folder/f"{arm}.json"),improved=arm!="baseline")
        if (folder/"matched.json").exists():
            keyword = read(folder/"matched.json")["baseline"]
            modes["keyword"] = rates({key:keyword[key] for key in ("relevant","presented","reference")})
        report["cases"][folder.name] = modes

    for arm in ("keyword","baseline","matched"):
        totals = Counter()
        summaries = 0
        findings = set()
        replays = 0
        citation_counts = Counter()
        stage_failures = 0
        elapsed = 0.0
        for modes in report["cases"].values():
            if arm not in modes:
                continue
            result = modes[arm]
            totals.update(result if arm == "keyword" else result["retrieval"])
            summaries += result.get("complete_model_summary",False)
            findings.update(result.get("normalized_verified_findings",[]))
            replays += result.get("replay_executions",0)
            citation_counts.update(result.get("citations",{}))
            stage_failures += len(result.get("stage_failures",[]))
            elapsed += result.get("including_proof_seconds",0)
        report[arm] = rates({key:totals[key] for key in ("relevant","presented","reference")})
        if arm != "keyword":
            report[arm].update(complete_summaries=summaries, unique_exact_findings=len(findings),
                               replay_executions=replays,
                               citations=rates({key:citation_counts[key] for key in ("relevant","presented","reference")}),
                               failed_stages=stage_failures, total_seconds_including_proof=round(elapsed,3))
    (args.folder/"comparison-metrics.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),
                                                     encoding="utf8")
    print(json.dumps({k:report[k] for k in ("keyword","baseline","matched")},indent=2))

if __name__ == "__main__":
    main()
