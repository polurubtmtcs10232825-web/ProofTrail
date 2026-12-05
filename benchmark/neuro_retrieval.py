"""Measure bounded keyword and hybrid retrieval on noisy development-only cases."""
from time import perf_counter
import tracemalloc

from benchmark.phase5.v2 import rank, scenario


def main():
    for hybrid in (False,True):
        recall = precision = elapsed = 0.0
        queries = relevant_queries = 0
        tracemalloc.start()
        for i in range(10):
            case,rows,_,tasks = scenario("validation",i)
            noisy = rows+[dict(rows[n%len(rows)],ref=f"noise-{n}",event_id=f"noise-{n:04}",
                              actor=f"routine-{n}",target=f"background-{n}",transaction_id=f"noise-tx-{n}",
                              text="routine transfer payment check karo") for n in range(250)]
            for question,relevant,_ in tasks:
                start=perf_counter()
                selected=rank(case,noisy,question,hybrid,4)
                elapsed+=perf_counter()-start
                hits=len({e["ref"] for e in selected}&set(relevant))
                precision+=hits/4
                queries+=1
                if relevant:
                    recall+=hits/len(relevant)
                    relevant_queries+=1
        _, peak=tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(dict(hybrid=hybrid,queries=queries,relevant_queries=relevant_queries,records_per_case=len(noisy),
                   recall_at_4=round(recall/relevant_queries,4),precision_at_4=round(precision/queries,4),
                   ms_per_query=round(elapsed*1000/queries,2),python_peak_bytes=peak))


if __name__=="__main__":
    main()
