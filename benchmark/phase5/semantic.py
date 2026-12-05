"""Optional offline semantic development arm. Requires a local multilingual encoder."""
import argparse
from pathlib import Path
from time import perf_counter
from benchmark.phase5.v2 import rank, scenario


def main():
    from sentence_transformers import SentenceTransformer
    parser=argparse.ArgumentParser()
    parser.add_argument("encoder",type=Path)
    args=parser.parse_args()
    model=SentenceTransformer(str(args.encoder.resolve(strict=True)),local_files_only=True,
                              device="cpu",trust_remote_code=False)
    hits=queries=positive=0
    recall=0.0
    start=perf_counter()
    for i in range(10):
        case,rows,_,tasks=scenario("validation",i)
        text=[" ".join(str(r.get(k,"")) for k in ("source","actor","target","text","transaction_id","status"))
              for r in rows]
        vectors=model.encode(text,normalize_embeddings=True)
        for question,relevant,_ in tasks:
            hybrid=rank(case,rows,question,True,12)
            vector=model.encode(question,normalize_embeddings=True)
            similarities=vectors @ vector
            semantic=sorted(range(len(rows)),key=lambda j:(-float(similarities[j]),rows[j]["event_id"]))[:12]
            scores={}
            for weight,order in ((3,hybrid),(1,[rows[j] for j in semantic])):
                for pos,r in enumerate(order):
                    scores[r["ref"]]=scores.get(r["ref"],0)+weight/(20+pos)
            top=sorted(scores,key=lambda ref:(-scores[ref],ref))[:4]
            overlap=len(set(top).intersection(relevant))
            hits+=overlap
            queries+=1
            if relevant:
                positive+=1
                recall+=overlap/len(relevant)
    print(dict(precision_at_4=hits/(4*queries),recall_at_4=recall/positive,
               ms_per_query=(perf_counter()-start)*1000/queries))


if __name__=="__main__":
    main()
