"""Measure local baseline and donor tensors against the official BF16 checkpoint via range reads.

Usage: python3 -I compare_official.py LOCAL_GGUF HF_DIR OUT_JSON
Reuses header parsing, donor range reads and dequantizers from compare.py (its preamble only).
"""
import json, math, os, struct, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "compare.py")).read().split("\nres = {")[0]
exec(compile(src, "compare.py", "exec"))  # defines LT, LD, DT, local_bytes, donor_bytes, deq, ROWB, stats

OREV = "de4b8e4d43b917e7706784d8bb445c9af86a3540"
OBASE = f"https://huggingface.co/Qwen/Qwen3.8-Flash-Next/resolve/{OREV}/"
WMAP = json.load(open(os.path.join(HDRDIR, "official_index.json")))["weight_map"]
OCACHE = os.path.join(HDRDIR, "official_ranges"); os.makedirs(OCACHE, exist_ok=True)
HDRS = {}
ofetched = [0]


def get(url, a, n):
    req = urllib.request.Request(url, headers={"Range": f"bytes={a}-{a + n - 1}", "User-Agent": "safetensors-range-reader"})
    err = None
    for _ in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r: data = r.read()
            if len(data) == n: return data
        except Exception as e: err = e
    raise RuntimeError(f"range read failed {url} {a}+{n}: {err}")


def shard_header(shard):
    if shard not in HDRS:
        cp = os.path.join(OCACHE, shard + ".hdr.json")
        if os.path.exists(cp): HDRS[shard] = json.load(open(cp))
        else:
            (n,) = struct.unpack("<Q", get(OBASE + shard, 0, 8))
            hdr = json.loads(get(OBASE + shard, 8, n)); hdr["__base__"] = 8 + n
            json.dump(hdr, open(cp, "w")); HDRS[shard] = hdr
    return HDRS[shard]


def official(name, start_elem, count):
    shard = WMAP[name]; hdr = shard_header(shard); t = hdr[name]
    assert t["dtype"] == "BF16", (name, t["dtype"])
    a = hdr["__base__"] + t["data_offsets"][0] + 2 * start_elem
    cp = os.path.join(OCACHE, f"{shard}_{a}_{2 * count}.bin")
    if os.path.exists(cp): b = open(cp, "rb").read()
    else:
        b = get(OBASE + shard, a, 2 * count); ofetched[0] += len(b); open(cp, "wb").write(b)
    return deq(30, b, count), t["shape"]


def err(ref, x):
    d2 = sum((a - b) ** 2 for a, b in zip(ref, x)); r2 = sum(a * a for a in ref)
    return math.sqrt(d2 / r2)


P = "model.language_model.layers."
res = {"inject": {}, "indexer": {}, "experts": {}, "gate_up_layout": None}

# Injection: GGUF [10240,4] (ggml ne0=10240) == official [4,10240] row-major.
for L in range(48):
    for k, hk in (("attn", "attn_hyper_connection"), ("ffn", "mlp_hyper_connection")):
        n = f"blk.{L}.hc_{k}_inject.weight"; cnt = 40960
        ref, shape = official(f"{P}{L}.{hk}.block_inject_weight.weight", 0, cnt)
        loc = deq(LT[n][1], local_bytes(n, 0, ROWB[LT[n][1]](cnt)), cnt)
        don = deq(DT[n][3], donor_bytes(n, 0, ROWB[DT[n][3]](cnt)), cnt)
        tiny = sum(1 for v in ref if v != 0 and abs(v) < 2.0 ** -14)
        res["inject"][n] = {"local_exact": sum(1 for a, b in zip(ref, loc) if a == b), "donor_exact": sum(1 for a, b in zip(ref, don) if a == b),
                            "n": cnt, "local_vs_official": stats(loc, ref), "donor_vs_official": stats(don, ref),
                            "official_nonzero_below_fp16_normal": tiny, "official_absmax": max(abs(v) for v in ref)}

# Indexer: official fused [640, 2560]: rows 0..511 q, 512..639 k.
for L in range(3, 48, 4):
    for k, r0, rows in (("q", 0, 512), ("k", 512, 128)):
        n = f"blk.{L}.indexer.{k}_proj.weight"; cnt = rows * 2560
        ref, _ = official(f"{P}{L}.self_attn.indexer.index_qk_proj.weight", r0 * 2560, cnt)
        loc = deq(LT[n][1], local_bytes(n, 0, ROWB[LT[n][1]](cnt)), cnt)
        don = deq(DT[n][3], donor_bytes(n, 0, ROWB[DT[n][3]](cnt)), cnt)
        res["indexer"][n] = {"local_rel_err": err(ref, loc), "local_exact": sum(1 for a, b in zip(ref, loc) if a == b),
                             "donor_exact": sum(1 for a, b in zip(ref, don) if a == b), "n": cnt, "local_cos": stats(loc, ref)["cos"]}

# Gate/up layout in the fused official tensor: concatenated [gate;up] or interleaved.
n = "blk.0.ffn_gate_exps.weight"
loc = deq(LT[n][1], local_bytes(n, 0, 4 * ROWB[LT[n][1]](2560)), 4 * 2560)
cat, _ = official(f"{P}0.mlp.experts.gate_up_proj", 0, 4 * 2560)
inter = []
for r in range(4): inter += official(f"{P}0.mlp.experts.gate_up_proj", 2 * r * 2560, 2560)[0]
res["gate_up_layout"] = {"concat_cos": stats(loc, cat)["cos"], "interleaved_cos": stats(loc, inter)["cos"]}
concat = res["gate_up_layout"]["concat_cos"] > res["gate_up_layout"]["interleaved_cos"]


def off_row(fam, e, r):  # element offset of row r of expert e's gate/up/down in the official tensor
    if fam == "down": return (e * 2560 + r) * 640
    if concat: return (e * 1280 + (r if fam == "gate" else 640 + r)) * 2560
    return (e * 1280 + 2 * r + (0 if fam == "gate" else 1)) * 2560


for L in (0, 2, 4, 17, 30, 47):
    for fam, K, R in (("gate", 2560, 640), ("up", 2560, 640), ("down", 640, 2560)):
        n = f"blk.{L}.ffn_{fam}_exps.weight"; oname = f"{P}{L}.mlp.experts." + ("down_proj" if fam == "down" else "gate_up_proj")
        for e in (0, 211, 511):
            for r0 in (0, R - 32):
                if fam == "down" or concat: ref = official(oname, off_row(fam, e, r0), 32 * K)[0]
                else:
                    ref = []
                    for r in range(r0, r0 + 32): ref += official(oname, off_row(fam, e, r), K)[0]
                lt, dt = LT[n][1], DT[n][3]
                loc = deq(lt, local_bytes(n, (e * R + r0) * ROWB[lt](K), 32 * ROWB[lt](K)), 32 * K)
                don = deq(dt, donor_bytes(n, (e * R + r0) * ROWB[dt](K), 32 * ROWB[dt](K)), 32 * K)
                el, ed = err(ref, loc), err(ref, don)
                res["experts"][f"{n}#e{e}r{r0}"] = {"local_type": lt, "donor_type": dt, "local_rel_err": el, "donor_rel_err": ed,
                                                     "donor_over_local": ed / el if el else None, "local_cos": stats(loc, ref)["cos"], "donor_cos": stats(don, ref)["cos"]}
res["official_bytes_fetched"] = ofetched[0]
json.dump(res, open(OUT, "w"), indent=1)
print("done; official MiB fetched", ofetched[0] / 2**20, "layout concat" if concat else "layout interleaved")
