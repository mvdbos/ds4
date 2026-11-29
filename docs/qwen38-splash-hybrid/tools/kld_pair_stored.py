"""Pair new kld_score.py results against stored per-case results of another model.

The stored file (e.g. evidence/kld_baseline_vs_C.json) holds per-case kl_sum, top1, nll_sum and nll_n for
its models, and a summary with kl_p99/kl_p999. kld_score.py's comparison needs only those per-case values,
so a model whose dumps were deleted can still be the paired base. Same formulas and bootstrap
(10,000 case-block resamples, seed 20261128) as kld_score.py.

Usage: kld_pair_stored.py STORED_JSON STORED_LABEL NEW_JSON OUT_JSON [BASE_NAME]
"""
import json, sys
import numpy as np

stored_p, slab, new_p, out_p = sys.argv[1:5]
bname = sys.argv[5] if len(sys.argv) > 5 else slab
S, N = json.load(open(stored_p)), json.load(open(new_p))
ids_ = list(N["per_case"])
assert set(ids_) == set(S["per_case"]), "case sets differ"
per_case = {}
for c in ids_:
    sp, np_ = S["per_case"][c], N["per_case"][c]
    for k in ("positions", "first_position", "n_tokens"):
        assert sp[k] == np_[k], f"{c}: {k} differs ({sp[k]} vs {np_[k]})"
    per_case[c] = {k: np_[k] for k in np_ if k != "models"}
    per_case[c]["models"] = {bname: sp["models"][slab], **np_["models"]}

labels = [bname] + list(N["summary"])
npos = np.array([per_case[c]["positions"] for c in ids_], dtype=np.float64)
summary = {bname: S["summary"][slab], **N["summary"]}
rng = np.random.default_rng(20261128)
comparisons = {}
for base in labels:
    for lab in labels:
        if lab == base or (base != bname and labels.index(lab) < labels.index(base)):
            continue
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
meta = {"stored": stored_p, "stored_label": slab, "base_name": bname, "new": new_p}
json.dump({"meta": meta, "summary": summary, "comparisons": comparisons, "per_case": per_case}, open(out_p, "w"), indent=1)
print(json.dumps({"summary": summary, "comparisons": comparisons}, indent=1))
