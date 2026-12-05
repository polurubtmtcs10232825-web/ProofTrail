"""Paired development/final execution with resumable, authenticated scope results."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from ai_assistant.scoped import run_scope
from benchmark.evaluate import write_json
from reports.bound_proof import canonical, export_bundle, replay_bundle


def paired_run(out, stem, snapshot, scope, question, key, generate):
    exchange = {}
    modes = {}
    def paired(url, payload):
        if not exchange:
            exchange["payload"] = payload
            start = perf_counter()
            try:
                exchange["raw"] = generate(url, payload)
            except OSError as exc:
                exchange["error"] = str(exc)
            finally:
                exchange["inference_seconds"] = perf_counter() - start
        if payload != exchange["payload"]:
            raise ValueError("Paired prompts differ")
        if "error" in exchange:
            raise OSError(exchange["error"])
        return exchange["raw"]

    with TemporaryDirectory(dir=out) as temporary:
        for mode in ("AI","DETERMINISTIC","COMBINED"):
            start = perf_counter()
            stages = dict(retrieval=0., verification=0., proof=0., replay=0.)
            run = run_scope(snapshot, scope, mode, question, transport=paired, timings=stages)
            stages["inference"] = exchange.get("inference_seconds",0.) if mode=="AI" else 0.
            for n,item in enumerate(run["proposals"]):
                if item["decision"]["status"] != "VERIFIED":
                    continue
                bundle = Path(temporary)/f"{stem}-{mode}-{n}.ptbundle"
                t = perf_counter()
                export_bundle(bundle,dict(snapshot,claim=item["claim"],decision=item["decision"]),key)
                stages["proof"] += perf_counter()-t
                t = perf_counter()
                item["replay"] = replay_bundle(bundle,trusted_key=key.public_key().public_bytes_raw())
                stages["replay"] += perf_counter()-t
                bundle.replace(out/bundle.name)
            run["elapsed_seconds"] = perf_counter()-start
            run["stages_seconds"] = stages
            modes[mode] = run
    data = dict(id=stem,freeze=out.name.removeprefix("results-"),scope=scope,question=question,
                exchange=exchange,modes=modes)
    write_json(out/f"{stem}.json",dict(data=data,signature=key.sign(canonical(data)).hex()))


def export_metrics(out, rows):
    if not rows:
        raise ValueError("No eligible questions")
    with (out/"metrics.csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.DictWriter(f, list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
    summary=[]
    for mode,category in sorted({(r["mode"],r["category"]) for r in rows if "tp" in r}):
        group=[r for r in rows if (r["mode"],r["category"])==(mode,category)]
        tp,fp,fn=(sum(r[k] for r in group) for k in ("tp","fp","fn"))
        summary.append(dict(mode=mode,category=category,n=len(group),tp=tp,fp=fp,fn=fn,
            precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None,
            f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
            exact=sum(r["exact_set"] for r in group)/len(group)))
    write_json(out/"summary.json",summary)
    lines=[]
    for i,r in enumerate(summary):
        y=48+24*i
        lines.append(f'<text x="4" y="{y}">{r["mode"]} {r["category"]} (n={r["n"]})</text>'
                     f'<rect x="390" y="{y-13}" width="{200*r["exact"]}" height="15" fill="#33768e"/>'
                     f'<text x="605" y="{y}">{r["exact"]:.1%}</text>')
    (out/"exact-set.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="680" height="{64+24*len(summary)}">'
        '<title>Exact set accuracy by mode and question category</title>'
        '<text x="4" y="20">Replay-backed exact set accuracy</text>'+''.join(lines)+'</svg>',encoding="utf8")
