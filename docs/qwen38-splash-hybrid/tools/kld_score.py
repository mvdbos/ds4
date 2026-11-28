"""Score Splash logit dumps against the BF16 references (QWEN38_SPLASH_HYBRID_PLAN.md, E1).

Per position, over the 248,077 valid token ids, in FP64: KL(reference || model), top-1 agreement with the
reference, and the model's NLL of the true next token. Positions are those a dump holds (END - ROWS - 1 ..
END - 1, see kld_dump.py); the 10 WikiText-2 rows drop their 55-token chat-template prefix, as their
reference's protocol does. Paired comparison: per case, then a case-block bootstrap (10,000 resamples of
the 24 cases) of the position-weighted mean difference between each model and the first.

Run with a Python that has numpy (Splash's bundled one: .../Resources/splash/python/bin/python3 -I).
Usage: kld_score.py REF_ROOT OUT_JSON LABEL=DUMP_DIR [LABEL=DUMP_DIR ...]
With KLD_REF_DUMP=DIR the reference is that dump (same windows) instead of the BF16 logits.
"""
import json, os, sys
import numpy as np

REF, OUT = sys.argv[1], sys.argv[2]
models = [a.split("=", 1) for a in sys.argv[3:]]
V = 248320


def window(ids, krows=8):
    """END and ROWS for a case: teacher forcing needs ordinary ids (Splash ends a forced cycle at a special
    token such as <|im_end|> or <think>), so the window lies in the longest run of ids < 248044; ROWS is a
    multiple of the verify rows below END. A case without special ids keeps END = n - 1."""
    best, start = (0, -1), None
    for i, t in enumerate(list(ids) + [248044]):
        if t < 248044 and start is None: start = i
        elif t >= 248044 and start is not None:
            if i - 1 - start > best[1] - best[0]: best = (start, i - 1)
            start = None
    a, b = best
    end = min(b, len(ids) - 1)
    return end, min((end - a) // krows * krows, (end - 1) // krows * krows)
valid = np.asarray(json.load(open(os.path.join(REF, "ref-jyohukuchan/vocab.json")))["valid_token_ids"], dtype=np.int64)
cases = [(c["id"], c["token_ids"], "jy") for c in json.load(open(os.path.join(REF, "ref-jyohukuchan/corpus/all-cases.json")))["cases"]]
for name in ("short", "code", "long4k"):
    cases.append(("splash_" + name, json.load(open(os.path.join(REF, "ref-splash-nitinpanj", name + ".passage.json")))[name]["ids"], "sp"))


REF_DUMP = os.environ.get("KLD_REF_DUMP")  # score against another model's dump instead of BF16 (e.g. KL(Q5 || U1))


class _Shift:
    def __init__(self, a, p0): self.a, self.p0, self.shape = a, p0, (a.shape[0] + p0, a.shape[1])
    def __getitem__(self, P): return self.a[P - self.p0]


def ref_rows(cid, src, n, p0=None, end=None):
    if REF_DUMP:
        return _Shift(np.memmap(os.path.join(REF_DUMP, f"{cid}-{end}.f32"), dtype="<f4", mode="r").reshape(-1, V), p0)
    if src == "jy": return np.memmap(os.path.join(REF, "ref-jyohukuchan/reference", cid + ".f32"), dtype="<f4", mode="r").reshape(-1, V)
    raw = np.memmap(os.path.join(REF, "ref-splash-nitinpanj", cid[len("splash_"):] + ".reference.bin"), dtype="<u2", mode="r").reshape(-1, V)
    return raw


def to_f64(rows, src):
    if src == "sp": return (rows.astype(np.uint32) << 16).view(np.float32)[:, valid].astype(np.float64)
    return np.asarray(rows)[:, valid].astype(np.float64)


def logsm(x):
    m = x.max(axis=1, keepdims=True); y = x - m
    return y - np.log(np.exp(y).sum(axis=1, keepdims=True))


pos_index = {int(t): i for i, t in enumerate(valid)}
per_case = {}
for cid, ids, src in cases:
    n = len(ids); end, rows = window(ids); p0 = end - rows - 1
    R = ref_rows(cid, src, n, p0, end)
    if REF_DUMP: src = "jy"
    first = max(p0, 55 if cid.startswith("wiki2_") else 0)
    positions = np.arange(first, min(end - 1, R.shape[0] - 1) + 1)  # the dump holds p0 .. END - 1
    per_case[cid] = {"n_tokens": n, "positions": int(len(positions)), "first_position": int(first), "models": {}}
    dumps = {lab: np.memmap(os.path.join(d, f"{cid}-{end}.f32"), dtype="<f4", mode="r").reshape(-1, V) for lab, d in models}
    acc = {lab: {"kl": [], "top1": [], "nll": []} for lab, _ in models}
    ref_nll = []
    for s in range(0, len(positions), 96):
        P = positions[s:s + 96]
        lr = logsm(to_f64(R[P], src)); pr = np.exp(lr)
        tgt = np.array([pos_index.get(int(ids[p + 1]), -1) if p + 1 < n else -1 for p in P])
        ok = tgt >= 0
        ref_nll.append(np.where(ok, -lr[np.arange(len(P)), np.maximum(tgt, 0)], np.nan))
        r_top = lr.argmax(axis=1)
        for lab, _ in models:
            lc = logsm(to_f64(dumps[lab][P - p0], "jy"))
            acc[lab]["kl"].append((pr * (lr - lc)).sum(axis=1))
            acc[lab]["top1"].append(lc.argmax(axis=1) == r_top)
            acc[lab]["nll"].append(np.where(ok, -lc[np.arange(len(P)), np.maximum(tgt, 0)], np.nan))
    per_case[cid]["ref_nll_mean"] = float(np.nanmean(np.concatenate(ref_nll)))
    for lab, _ in models:
        kl = np.concatenate(acc[lab]["kl"]); t1 = np.concatenate(acc[lab]["top1"]); nll = np.concatenate(acc[lab]["nll"])
        per_case[cid]["models"][lab] = {"kl_sum": float(kl.sum()), "kl_mean": float(kl.mean()), "kl_p99": float(np.percentile(kl, 99)),
                                        "kl_max": float(kl.max()), "top1": float(t1.mean()), "nll_mean": float(np.nanmean(nll)),
                                        "nll_sum": float(np.nansum(nll)), "nll_n": int(np.isfinite(nll).sum())}
        np.save(os.path.join(dict(models)[lab], f"kl_{cid}.npy"), kl)
    print(cid, {lab: round(per_case[cid]["models"][lab]["kl_mean"], 5) for lab, _ in models}, flush=True)

labels = [lab for lab, _ in models]
ids_ = list(per_case)
npos = np.array([per_case[c]["positions"] for c in ids_], dtype=np.float64)
summary = {}
for lab in labels:
    kl_sum = np.array([per_case[c]["models"][lab]["kl_sum"] for c in ids_])
    t1 = np.array([per_case[c]["models"][lab]["top1"] for c in ids_])
    nll_sum = np.array([per_case[c]["models"][lab]["nll_sum"] for c in ids_]); nll_n = np.array([per_case[c]["models"][lab]["nll_n"] for c in ids_])
    allkl = np.concatenate([np.load(os.path.join(dict(models)[lab], f"kl_{c}.npy")) for c in ids_])
    summary[lab] = {"kl_mean": float(kl_sum.sum() / npos.sum()), "kl_case_macro": float(np.mean(kl_sum / npos)),
                    "kl_p99": float(np.percentile(allkl, 99)), "kl_p999": float(np.percentile(allkl, 99.9)),
                    "top1": float((t1 * npos).sum() / npos.sum()), "nll_mean": float(nll_sum.sum() / nll_n.sum()), "positions": int(npos.sum())}
rng = np.random.default_rng(20261128)
base = labels[0]
comparisons = {}
for lab in labels[1:]:
    d_kl = np.array([per_case[c]["models"][lab]["kl_sum"] - per_case[c]["models"][base]["kl_sum"] for c in ids_])
    d_t1 = np.array([(per_case[c]["models"][lab]["top1"] - per_case[c]["models"][base]["top1"]) * per_case[c]["positions"] for c in ids_])
    d_nll = np.array([per_case[c]["models"][lab]["nll_sum"] - per_case[c]["models"][base]["nll_sum"] for c in ids_])
    nn = np.array([per_case[c]["models"][base]["nll_n"] for c in ids_], dtype=np.float64)
    boots = {"kl": [], "top1": [], "nll": []}
    for _ in range(10000):
        k = rng.integers(0, len(ids_), len(ids_))
        boots["kl"].append(d_kl[k].sum() / npos[k].sum()); boots["top1"].append(d_t1[k].sum() / npos[k].sum()); boots["nll"].append(d_nll[k].sum() / nn[k].sum())
    ci = {m: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] for m, v in boots.items()}
    worse = [c for c in ids_ if per_case[c]["models"][lab]["kl_mean"] > per_case[c]["models"][base]["kl_mean"]]
    comparisons[f"{lab}-{base}"] = {"kl_mean_diff": float(d_kl.sum() / npos.sum()), "kl_rel_change": float(d_kl.sum() / npos.sum() / summary[base]["kl_mean"]),
                                    "top1_diff": float(d_t1.sum() / npos.sum()), "nll_diff": float(d_nll.sum() / nn.sum()), "ci95": ci,
                                    "cases_better": len(ids_) - len(worse), "cases_worse": worse}
json.dump({"summary": summary, "comparisons": comparisons, "per_case": per_case}, open(OUT, "w"), indent=1)
print(json.dumps({"summary": summary, "comparisons": comparisons}, indent=1))
