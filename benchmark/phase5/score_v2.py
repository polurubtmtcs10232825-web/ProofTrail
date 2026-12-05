"""Score exact row citations on development queries. Invalid output earns zero true positives."""
import json
from statistics import median
from benchmark.phase5.v2 import ROOT


def score(rows):
    tp=fp=fn=valid=exact=abstain=negatives=0
    times=[]
    for selected,expected,latency in rows:
        valid+=selected is not None
        truth=set(expected)
        predicted=set(selected or [])
        tp+=len(predicted & truth)
        fp+=len(predicted-truth)
        fn+=len(truth-predicted)
        exact+=selected is not None and predicted==truth
        negatives+=not truth
        abstain+=not truth and selected==[]
        times.append(latency)
    def ratio(a,b):
        return round(a/b,4) if b else None
    return dict(n=len(times),valid=valid,precision=ratio(tp,tp+fp),recall=ratio(tp,tp+fn),
                f1=ratio(2*tp,2*tp+fp+fn),exact_scope=ratio(exact,len(times)),
                correct_abstention=ratio(abstain,negatives),median_seconds=median(times))


def main():
    data=[json.loads(p.read_text()) for p in (ROOT/"selector-v1").glob("*.json")]
    print("Compact ungated",score([(r["selected"],r["expected"],r["seconds"]) for r in data]))
    paired=[json.loads(p.read_text()) for p in (ROOT/"paired-validation-0").glob("question-*.json")]
    for arm in ("baseline","compact"):
        rows=[]
        for r in paired:
            dec=r[arm]
            # Count wrong, invalid, or uncited proposals as false positives.
            selected=None if dec is None else [
                r["aliases"].get(d["references"][0],"?") if d["decision"]["status"]=="VERIFIED"
                and d["claim"].get("status")=="SUCCESS" and len(d.get("references",[]))==1 else f"invalid-{i}"
                for i,d in enumerate(dec)]
            rows.append((selected,r["expected"],r["seconds"]))
        if rows:
            metrics=score(rows)
            if arm=="compact":
                metrics.pop("median_seconds")
            print(arm,metrics)


if __name__=="__main__":
    main()
