#!/usr/bin/env python3
"""Summarize a gate.sh directory: exactness first, then the ABBA speeds."""
import csv, filecmp, glob, json, os, statistics, sys

out = sys.argv[1]
j = lambda p: json.load(open(os.path.join(out, p)))

def same(a, b):
    return os.path.exists(a) and os.path.exists(b) and filecmp.cmp(a, b, shallow=False)

print("== exactness")
print("plain 16K serial rows identical:", same(f"{out}/rows-ctrl.rows.f32", f"{out}/rows-cand.rows.f32"))
print("plain 16K tokens identical:", same(f"{out}/rows-ctrl.tokens.json", f"{out}/rows-cand.tokens.json"))
blocks = sorted({os.path.basename(p).split("-")[0] for p in glob.glob(f"{out}/b*-*-mtp16k.result.json")})
arms = {b: os.path.basename(glob.glob(f"{out}/{b}-*-mtp16k.result.json")[0]).split("-")[1] for b in blocks}
ref = blocks[0]
for kind in ("plain16k", "mtp16k"):
    for b in blocks[1:]:
        t = same(f"{out}/{ref}-{arms[ref]}-{kind}.tokens.json", f"{out}/{b}-{arms[b]}-{kind}.tokens.json")
        print(f"{kind} tokens {ref}/{arms[ref]} vs {b}/{arms[b]}:", t)
    plans = {b: [json.loads(l)["committed"] for l in open(f"{out}/{b}-{arms[b]}-{kind}.cycles.jsonl")] for b in blocks}
    print(f"{kind} cycle plans identical across arms:", len({tuple(p) for p in plans.values()}) == 1)
ref_dir = f"{out}/{ref}-{arms[ref]}-bench-logits"
for b in blocks[1:]:
    d = f"{out}/{b}-{arms[b]}-bench-logits"
    names = sorted(os.listdir(ref_dir))
    ok = names == sorted(os.listdir(d)) and all(same(f"{ref_dir}/{n}", f"{d}/{n}") for n in names)
    print(f"prefill frontier logits {ref}/{arms[ref]} vs {b}/{arms[b]} ({len(names)} files):", ok)

print("== speed (ABBA)")
rows = {"ctrl": {}, "cand": {}}
for b in blocks:
    a = arms[b]
    for kind in ("plain16k", "mtp16k"):
        rows[a].setdefault(kind, []).append(j(f"{b}-{a}-{kind}.result.json")["decode_tps"])
    for r in csv.DictReader(open(f"{out}/{b}-{a}-bench.csv")):
        c = r["ctx_tokens"]
        rows[a].setdefault(f"bench{c}-prefill", []).append(float(r["prefill_tps"]))
        rows[a].setdefault(f"bench{c}-decode", []).append(float(r["gen_steady_tps"]))
for k in rows["ctrl"]:
    c, n = statistics.mean(rows["ctrl"][k]), statistics.mean(rows["cand"][k])
    print(f"{k:24s} ctrl {c:8.2f}  cand {n:8.2f}  {100 * (n / c - 1):+6.2f}%   runs {rows['ctrl'][k]} {rows['cand'][k]}")
