import json
from time import perf_counter

import psutil
from ai_assistant.semantic_index import Encoder,Index,fingerprint
from benchmark.phase5.v2 import rank,scenario


def main():
    encoder=Encoder("benchmark_runs/encoder-e5-small")
    totals={arm:[0,0,0] for arm in ("keyword","hybrid","semantic","semantic-hybrid")}
    start=perf_counter()
    build=0
    peak=0
    for i in range(10):
        case,rows,_,tasks=scenario("validation",i)
        rows=rows+[dict(rows[n%len(rows)],ref=f"noise-{n}",event_id=f"noise-{n:04}",actor=f"routine-{n}",
                       target=f"background-{n}",transaction_id=f"noise-tx-{n}",text="routine transfer payment check karo") for n in range(250)]
        snap=fingerprint(rows)
        t=perf_counter()
        idx=Index(case,snap,rows,encoder)
        build+=perf_counter()-t
        for q,relevant,_ in tasks:
            for arm,v in totals.items():
                t=perf_counter()
                if arm in ("keyword","hybrid"):
                    found=rank(case,rows,q,arm=="hybrid",4)
                else:
                    other=rank(case,rows,q,True,12) if arm=="semantic-hybrid" else []
                    found=idx.query(case,snap,q,4,other)
                v[2]+=perf_counter()-t
                hits=len(set(relevant)&{r["ref"] for r in found})
                v[0]+=hits/len(relevant) if relevant else 0
                v[1]+=hits/4
        peak=max(peak,psutil.Process().memory_info().rss)
    print(json.dumps(dict(scores={a:[v[0]/110,v[1]/120,v[2]*1000/120] for a,v in totals.items()},
                          build_seconds=build,sampled_rss=peak,elapsed=perf_counter()-start)))


if __name__=="__main__":
    main()
