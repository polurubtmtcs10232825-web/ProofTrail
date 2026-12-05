"""Summarize completed confirmation caches; refuses incomplete or mismatched arms."""
import hashlib
import json
from statistics import median

from benchmark.phase5.balanced import ROOT
from benchmark.phase5.expanded import parse_response


def main():
    lines=(ROOT/"confirmation.jsonl").read_text(encoding="utf8").splitlines()[6:]
    print("| Protocol | Arm | Task | Valid | Hits / proposals / expected | F1 | Exact | Correct empty | Incorrect empty | Median s |")
    print("|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for protocol in ("plain-v1","finite-json-v1"):
        for arm in ("base","authored","teacher"):
            tag="untuned" if arm=="base" else hashlib.sha256(
                (ROOT/f"qlora-{arm}-54/adapter/adapter_model.safetensors").read_bytes()).hexdigest()
            rows=[]
            for line in lines:
                row=json.loads(line)
                path=ROOT/"confirmation-runs"/protocol/tag/(hashlib.sha256(line.encode()).hexdigest()+".json")
                run=json.loads(path.read_text())
                try:
                    pred=parse_response(run["raw"],row)["claims"]
                except ValueError:
                    pred=None
                rows.append((row["category"].startswith("probe-"),json.loads(row["response"])["claims"],pred,run["seconds"]))
            for label in ("all","discovery","verification request"):
                group=[x for x in rows if label=="all" or x[0]==(label=="verification request")]
                hit=sum(bool(g) and p==g for _,g,p,_ in group)
                predicted=sum(bool(p) for _,g,p,_ in group)
                expected=sum(bool(g) for _,g,p,_ in group)
                n=len(group)
                print(f"| {protocol} | {arm} | {label} | {sum(p is not None for _,g,p,_ in group)}/{n} | "
                      f"{hit}/{predicted}/{expected} | {2*hit/(predicted+expected):.3f} | "
                      f"{sum(p==g for _,g,p,_ in group)}/{n} | {sum(not g and p==[] for _,g,p,_ in group)}/{n-expected} | "
                      f"{sum(bool(g) and p==[] for _,g,p,_ in group)}/{expected} | {median(x[3] for x in group):.3f} |")


if __name__=="__main__":
    main()
