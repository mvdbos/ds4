"""Verify a built candidate (QWEN38_SPLASH_HYBRID_PLAN.md, Build step 4).

- Changed expert tensors: decode one expert's first 32 rows and measure relative RMS error against official
  BF16 (HTTP range reads). It must fall within ±15% of the weight screen's value for its format, and its
  cosine with the baseline's same expert must be > 0.98 (right expert, right orientation).
- F tensors (indexers, injection): must be bit-exact to official BF16.
- Every other tensor: payload SHA-256 must equal the baseline's (the PLE table included).

Usage: python3 -I verify_candidate.py CANDIDATE BASELINE HF_DIR BUILD_MANIFEST OUT_JSON
HF_DIR holds the donor header copies and official index/range cache that compare.py and compare_official.py use.
"""
import hashlib, json, math, os, sys
from concurrent.futures import ThreadPoolExecutor

CAND, BASE, HF, BUILD, OUT = sys.argv[1:6]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = [sys.argv[0], CAND, HF, OUT]
g = {"__file__": os.path.join(HERE, "compare_official.py"), "__name__": "verify"}
src = open(os.path.join(HERE, "compare_official.py")).read().split('\nP = "model.language_model.layers."')[0]
exec(compile(src, "compare_official.py", "exec"), g)  # LT/LD = candidate header; official(), deq, ROWB, stats, err
LT, LD, deq, ROWB, stats, err, official, parse = g["LT"], g["LD"], g["deq"], g["ROWB"], g["stats"], g["err"], g["official"], g["parse"]
ROWB[1] = lambda k: 2 * k
build = json.load(open(BUILD))
changed = {c["tensor"]: c for c in build["changes"]}
with open(BASE, "rb") as f: BT, BD = parse(f.read(16 << 20))
EXPECT = {7: 0.035, 8: 0.0054, 13: 0.037, 14: 0.0183}
P = "model.language_model.layers."
res = {"experts": {}, "fidelity": {}, "unchanged": {}, "failures": []}


def read(path, d0, off, n):
    with open(path, "rb") as f: f.seek(d0 + off); return f.read(n)


for name, c in changed.items():
    dims, tt, off = LT[name]
    if c["kind"] == "appended":
        L = int(name.split(".")[1]); fam = name.split(".")[2].split("_")[1]
        K, R = (640, 2560) if fam == "down" else (2560, 640)
        e = (L * 97 + {"gate": 0, "up": 1, "down": 2}[fam] * 31) % 512
        cand = deq(tt, read(CAND, LD, off + e * R * ROWB[tt](K), 32 * ROWB[tt](K)), 32 * K)
        bd, bt, boff = BT[name]
        base = deq(bt, read(BASE, BD, boff + e * R * ROWB[bt](K), 32 * ROWB[bt](K)), 32 * K)
        if fam == "down": ref = official(f"{P}{L}.mlp.experts.down_proj", e * 2560 * 640, 32 * 640)[0]
        else: ref = official(f"{P}{L}.mlp.experts.gate_up_proj", (e * 1280 + (0 if fam == "gate" else 640)) * 2560, 32 * 2560)[0]
        rel = err(ref, cand); cos_b = stats(cand, base)["cos"]; exp = EXPECT[tt]
        ok = 0.85 * exp <= rel <= 1.15 * exp and cos_b > 0.98
        res["experts"][name] = {"expert": e, "type": tt, "rel_err_vs_official": rel, "expected": exp, "cos_vs_baseline": cos_b,
                                "baseline_rel_err": err(ref, base), "ok": ok}
        if not ok: res["failures"].append(name)
    else:
        L = int(name.split(".")[1]); cnt = dims[0] * dims[1]
        cand = deq(tt, read(CAND, LD, off, ROWB[tt](dims[0]) * dims[1]), cnt)
        if ".indexer." in name:
            r0 = 0 if ".q_proj" in name else 512
            ref = official(f"{P}{L}.self_attn.indexer.index_qk_proj.weight", r0 * 2560, cnt)[0]
        else:
            hk = "attn_hyper_connection" if "hc_attn" in name else "mlp_hyper_connection"
            ref = official(f"{P}{L}.{hk}.block_inject_weight.weight", 0, cnt)[0]
        exact = sum(1 for a, b in zip(ref, cand) if a == b)
        res["fidelity"][name] = {"n": cnt, "exact": exact, "ok": exact == cnt}
        if exact != cnt: res["failures"].append(name)

SIZES = {0: (1, 4), 1: (1, 2), 30: (1, 2), 8: (32, 34), 12: (256, 144), 13: (256, 176), 14: (256, 210), 39: (32, 17), 7: (32, 24)}


def nbytes(dims, t):
    n = 1
    for d in dims: n *= d
    be, bb = SIZES[t]; return n // be * bb


def sha_range(path, start, n):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        f.seek(start); left = n
        while left:
            b = f.read(min(64 << 20, left)); h.update(b); left -= len(b)
    return h.hexdigest()


def check(name):
    dims, tt, off = LT[name]; bd, bt, boff = BT[name]
    n = nbytes(dims, tt)
    same = (tt == bt and dims == bd and sha_range(CAND, LD + off, n) == sha_range(BASE, BD + boff, n))
    return name, n, same


todo = [n for n in LT if n not in changed]
with ThreadPoolExecutor(6) as ex:
    for name, n, same in ex.map(check, todo):
        res["unchanged"][name] = {"bytes": n, "identical": same}
        if not same: res["failures"].append(name)
res["summary"] = {"experts_checked": len(res["experts"]), "experts_ok": sum(v["ok"] for v in res["experts"].values()),
                  "fidelity_checked": len(res["fidelity"]), "fidelity_ok": sum(v["ok"] for v in res["fidelity"].values()),
                  "unchanged_checked": len(res["unchanged"]), "unchanged_identical": sum(v["identical"] for v in res["unchanged"].values()),
                  "unchanged_GiB": round(sum(v["bytes"] for v in res["unchanged"].values()) / 2**30, 2), "failures": res["failures"]}
json.dump(res, open(OUT, "w"), indent=1)
print(json.dumps(res["summary"], indent=1))
sys.exit(1 if res["failures"] else 0)
