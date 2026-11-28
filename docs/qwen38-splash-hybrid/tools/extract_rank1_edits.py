"""Recover a release's rank-1 refusal edits from its BF16 weights (UNCENSOR_RESEARCH.md, U2).

For each residual writer W (official) and W_h (release), both [out=2560, in]: D = W_h - W. A Heretic/abliteration
edit has the form D = -w * r (r^T W). Per tensor: r = leading left singular vector of D (sign fixed so w > 0),
w = -<r^T D, r^T W> / |r^T W|^2, the rank-1 energy of D, and the residual |D - (-w r r^T W)| / |D| (BF16 storage
noise only, if the model holds). Expert tensors are sampled (st_range_fetch --experts). Also checks that
untouched families (gate_up samples) are bit-identical.

Writes EDITS.npz (names in GGUF naming, r, s) for ablate_build.py and a JSON report.
Usage: python3 -I extract_rank1_edits.py OFFICIAL_DIR RELEASE_DIR OUT_NPZ OUT_JSON
"""
import sys, os, json, re, numpy as np
OFF, REL, ONPZ, OJSON = sys.argv[1:5]

def load(d, name):
    m = json.load(open(os.path.join(d, name + ".json")))
    a = np.fromfile(os.path.join(d, name + ".bf16"), "<u2")
    return (a.astype(np.uint32) << 16).view(np.float32).reshape(m["shape"]).astype(np.float64)

def off_expert(name, e):  # slice expert e from the full official tensor without loading all of it
    m = json.load(open(os.path.join(OFF, name + ".json"))); sh = m["shape"]; per = sh[1] * sh[2]
    a = np.fromfile(os.path.join(OFF, name + ".bf16"), "<u2", count=per, offset=2 * e * per)
    return (a.astype(np.uint32) << 16).view(np.float32).reshape(sh[1:]).astype(np.float64)

def fit(W, H):
    D = H - W; nD = np.linalg.norm(D)
    if nD == 0: return dict(changed=False)
    # leading singular pair by power iteration on D D^T (2560 x 2560)
    G = D @ D.T; u = np.linalg.eigh(G)[1][:, -1]
    e1 = float(u @ G @ u / np.trace(G))
    rw = u @ W; w = -float((u @ D) @ rw / (rw @ rw))
    if w < 0: u = -u; w = -w
    res = float(np.linalg.norm(D - (-w) * np.outer(u, u @ W)) / nD)
    return dict(changed=True, r=u, w=w, rank1_energy=e1, residual=res, rel_change=float(nD / np.linalg.norm(W)))

GG = {"linear_attn.out_proj.weight": "ssm_out.weight", "self_attn.o_proj.weight": "attn_output.weight",
      "mlp.shared_expert.down_proj.weight": "ffn_down_shexp.weight", "ple.value_proj.weight": "ple_value.weight",
      "mlp.experts.down_proj": "ffn_down_exps.weight"}
rep = {"tensors": {}, "untouched_checks": {}}; names, rs, ss = [], [], []
files = sorted(f[:-5] for f in os.listdir(REL) if f.endswith(".json") and f.startswith("model.language_model"))
for f in files:
    m = re.match(r"model\.language_model\.layers\.(\d+)\.(.+?)(?:\.e(\d+))?$", f); L, fam, e = int(m.group(1)), m.group(2), m.group(3)
    if fam == "mlp.experts.gate_up_proj":  # untouched family: release sample must equal the official sample
        rep["untouched_checks"][f] = bool((load(REL, f) == load(os.path.join(os.path.dirname(OFF.rstrip("/")), "official-sample"), f)).all()); continue
    W = off_expert(f"model.language_model.layers.{L}.{fam}", int(e)) if e is not None else load(OFF, f)
    r = fit(W, load(REL, f)); key = f"blk.{L}.{GG[fam]}" + (f"#e{e}" if e is not None else "")
    rep["tensors"][key] = {k: v for k, v in r.items() if k != "r"}
    if r.get("changed"): rep["tensors"][key]["r_index"] = len(names) + 0; names.append(key); rs.append(r["r"]); ss.append(r["w"])
    print(key, {k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items() if k != "r"}, flush=True)
# collapse expert samples: one (r, w) per expert tensor, checking agreement across the sampled experts
R = dict(zip(names, rs)); S = dict(zip(names, ss)); fin_n, fin_r, fin_s = [], [], []
for n in sorted({k.split("#")[0] for k in names}):
    ks = [k for k in names if k.split("#")[0] == n]
    rr = np.array([R[k] for k in ks]); w = np.array([S[k] for k in ks])
    cos = [float(abs(rr[0] @ x)) for x in rr]; r0 = rr[0] * np.sign(rr @ rr[0])[:, None]; rm = r0.mean(0); rm /= np.linalg.norm(rm)
    if len(ks) > 1: rep["tensors"][n + "#agreement"] = dict(n=len(ks), min_cos=min(cos), w=w.tolist())
    fin_n.append(n); fin_r.append(rm); fin_s.append(float(w.mean()))
# per-layer direction agreement across families
by_layer = {}
for n, r in zip(fin_n, fin_r): by_layer.setdefault(int(n.split(".")[1]), []).append((n, r))
rep["layer_direction_min_cos"] = {L: float(min(abs(a[1] @ b[1]) for a in v for b in v)) for L, v in by_layer.items()}
np.savez(ONPZ, names=np.array(fin_n), r=np.array(fin_r), s=np.array(fin_s))
rep["n_edited"] = len(fin_n)
json.dump(rep, open(OJSON, "w"), indent=1)
print("EDITED", len(fin_n), "untouched gate_up identical:", all(rep["untouched_checks"].values()) if rep["untouched_checks"] else None)
