"""Frozen, CPU-only multilingual E5 index over an immutable packet."""
from copy import deepcopy
import hashlib
import json


def fingerprint(rows):
    return hashlib.sha256(json.dumps(rows,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


class Encoder:
    def __init__(self, path):
        from transformers import AutoModel, AutoTokenizer
        import torch
        torch.set_num_threads(4)
        self.torch=torch
        self.tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True)
        self.model=AutoModel.from_pretrained(path,local_files_only=True).cpu().eval()

    def encode(self,texts,prefix):
        vectors=[]
        with self.torch.inference_mode():
            for start in range(0,len(texts),32):
                batch=self.tokenizer([prefix+t for t in texts[start:start+32]],return_tensors="pt",
                                     truncation=True,max_length=256,padding=True)
                hidden=self.model(**batch).last_hidden_state
                mask=batch["attention_mask"].unsqueeze(-1)
                vectors.append(self.torch.nn.functional.normalize((hidden*mask).sum(1)/mask.sum(1)))
        return self.torch.cat(vectors)


class Index:
    def __init__(self,case,snapshot,rows,encoder):
        if not rows or any(r["case_id"]!=case for r in rows) or len({r["event_id"] for r in rows})!=len(rows):
            raise ValueError("Mixed, empty or duplicate event inventory")
        self.identity=(case,snapshot)
        self.rows=sorted(deepcopy(rows),key=lambda r:r["event_id"])
        self.encoder=encoder
        self.vectors=encoder.encode([" ".join(str(r.get(k,"")) for k in
            ("source","actor","target","transaction_id","status","time","text")) for r in self.rows],"passage: ")

    def query(self,case,snapshot,question,k,hybrid=()):
        if (case,snapshot)!=self.identity:
            raise ValueError("Index belongs to another snapshot")
        q=self.encoder.encode([question],"query: ")[0]
        sim=(self.vectors@q).tolist()
        order=sorted(range(len(sim)),key=lambda i:(-sim[i],self.rows[i]["event_id"]))
        ranked=[self.rows[i] for i in order[:max(k,12)]]
        if not hybrid:
            return deepcopy(ranked[:k])
        scores={}
        for weight,channel in ((3,hybrid),(1,ranked)):
            for i,r in enumerate(channel):
                scores[r["event_id"]]=scores.get(r["event_id"],0)+weight/(20+i)
        return deepcopy(sorted((r for r in self.rows if r["event_id"] in scores),
                      key=lambda r:(-scores[r["event_id"]],r["event_id"]))[:k])
