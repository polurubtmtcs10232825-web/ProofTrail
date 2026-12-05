"""Aggregate reviewed development controls without pooling distinct datasets."""
import json
from pathlib import Path
from statistics import mean

def main():
    rows=[json.loads(p.read_text()) for p in Path("benchmark_runs/release-development").glob("*.json")]
    for mode in ("AI","DETERMINISTIC","COMBINED"):
        for intent in ("DISCOVER","VERIFY"):
            planned=predicted=correct=verified=bad=missing=0
            elapsed=[]; proposal=[]
            for r in rows:
                if r["scope"]["operation"]!=intent:continue
                m=r["modes"][mode]; run=m["run"]
                expected=(intent=="VERIFY" or r["expected"]["verdict"]=="VERIFIED")
                planned+=expected
                predicted+=len(run["proposals"])+len(run["rejected"])
                for item in run["proposals"]:
                    if expected and item["claim"]==r["expected"]["claim"]:correct+=1
                    bad+=item["decision"]["status"] in ("REFUTED","VERIFIED") and item["decision"]["status"]!=r["expected"]["verdict"]
                verified+=len(m["proofs"])
                missing+=r["expected"]["verdict"]=="VERIFIED" and not m["proofs"]
                elapsed.append(m["investigation_and_replay_seconds"]);proposal.append(m["proposal_seconds"])
            print(mode,intent,"hits/submitted/expected",correct,predicted,planned,"verified",verified,
                  "false accepts/refutations",bad,"missed verified",missing,"mean proposal/with replay",
                  round(mean(proposal),3),round(mean(elapsed),3))
if __name__=="__main__":main()
