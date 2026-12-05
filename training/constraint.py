"""Finite grammar for the single-proposition confirmation protocol."""
import json
from itertools import permutations

def constraint(tokenizer, prompt_length, row):
    records=json.loads(row["prompt"].split("\n",1)[1])["evidence"]
    answers=[[]]
    for event in records:
        if event["source"]=="UPI":
            answers.append([["TRANSFER",event["ref"]]])
    for a,b in permutations(records,2):
        answers.append([["TIME_ORDER",a["ref"],b["ref"]]])
        if a["source"]=="CDR" and b["source"]=="UPI":
            answers.append([["CALL_BEFORE",a["ref"],b["ref"]]])
    tree={}
    for claims in answers:
        node=tree
        for token in tokenizer.encode(json.dumps({"claims":claims},separators=(",",":")),add_special_tokens=False):
            node=node.setdefault(token,{})
        node[tokenizer.eos_token_id]={}
    def allowed(batch, ids):
        node=tree
        for token in ids[prompt_length:].tolist():
            node=node[token]
        return list(node)
    return allowed
