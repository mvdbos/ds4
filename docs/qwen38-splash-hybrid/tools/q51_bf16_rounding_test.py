"""Decisive route (b) test (UNCENSOR_RESEARCH.md, section 3): is the donor's Q5_1 ffn_down_exps exactly
ggml's imatrix Q5_1 of the official BF16 weights with Unsloth's imatrix?

For each LAYER and sampled expert: range-read official BF16 mlp.experts.down_proj[e] from
Qwen/Qwen3.8-Flash-Next@de4b8e4d (3.3 MB per expert, cached in CACHE_DIR), quantize it with
ggml_quantize_chunk(Q5_1, imatrix = in_sum2[e] / counts[e], as llama-quantize normalizes it), and compare
byte for byte with the deployed GGUF's donor payload. Also: relative RMS error of donor and re-quantized
vs BF16, and the same without imatrix.

Usage: python3 -I q51_bf16_rounding_test.py TOOLS_DIR MODEL_GGUF_OR_PARTS_DIR IMATRIX_GGUF LIBGGML_BASE CACHE_DIR OUT_JSON LAYER[,LAYER] [STRIDE=16]
"""
import sys, os, json, struct, ctypes, urllib.request, numpy as np
sys.path.insert(0, sys.argv[1]); from gguf_idx import index
MODEL, IMAT, LIB, CACHE, OUT = sys.argv[2:7]
LAYERS = [int(x) for x in sys.argv[7].split(",")]; STRIDE = int(sys.argv[8]) if len(sys.argv) > 8 else 16
REV = "de4b8e4d43b917e7706784d8bb445c9af86a3540"
BASE = f"https://huggingface.co/Qwen/Qwen3.8-Flash-Next/resolve/{REV}/"
os.makedirs(CACHE, exist_ok=True)
fetched = [0]

def get(url, a, n, cp=None):
    if cp and os.path.exists(cp) and os.path.getsize(cp) == n: return open(cp, "rb").read()
    req = urllib.request.Request(url, headers={"Range": f"bytes={a}-{a+n-1}", "User-Agent": "safetensors-range-reader"})
    for _ in range(4):
        try:
            with urllib.request.urlopen(req, timeout=300) as r: b = r.read()
            if len(b) == n:
                fetched[0] += n
                if cp: open(cp, "wb").write(b)
                return b
        except Exception as e: err = e
    raise RuntimeError(f"range read failed {url} {a}+{n}")

idx_p = os.path.join(CACHE, "index.json")
if not os.path.exists(idx_p): open(idx_p, "wb").write(urllib.request.urlopen(urllib.request.Request(BASE + "model.safetensors.index.json", headers={"User-Agent": "safetensors-range-reader"})).read())
WMAP = json.load(open(idx_p))["weight_map"]
def header(shard):
    cp = os.path.join(CACHE, shard + ".hdr.json")
    if os.path.exists(cp): return json.load(open(cp))
    (n,) = struct.unpack("<Q", get(BASE + shard, 0, 8)); h = json.loads(get(BASE + shard, 8, n)); h["__base__"] = 8 + n
    json.dump(h, open(cp, "w")); return h

lib = ctypes.CDLL(LIB); q = lib.ggml_quantize_chunk; q.restype = ctypes.c_size_t
q.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int64, ctypes.c_int64, ctypes.c_int64, ctypes.c_void_p]
def quant(x, w):
    x = np.ascontiguousarray(x, np.float32); out = np.zeros(x.size // 32 * 24, np.uint8)
    q(7, x.ctypes.data, out.ctypes.data, 0, x.shape[0], x.shape[1], None if w is None else np.ascontiguousarray(w, np.float32).ctypes.data)
    return out
def deq(raw, rows, cols):
    b = np.frombuffer(raw, np.uint8).reshape(-1, 24)
    d = b[:, 0:2].copy().view('<f2').astype(np.float32); m = b[:, 2:4].copy().view('<f2').astype(np.float32)
    qh = b[:, 4:8].copy().view('<u4')[:, 0]; qs = b[:, 8:24]
    lo = np.concatenate([qs & 0xF, qs >> 4], axis=1).astype(np.uint32)
    qq = lo | (((qh[:, None] >> np.arange(32, dtype=np.uint32)[None, :]) & 1) << 4)
    return (qq * d + m).reshape(rows, cols)
rel = lambda a, ref: float(np.linalg.norm(a - ref) / np.linalg.norm(ref))

# MODEL_GGUF may be one GGUF or a directory of split GGUF parts (e.g. the donor's Q5-PLE8/)
parts = sorted(os.path.join(MODEL, f) for f in os.listdir(MODEL) if f.endswith(".gguf") and not f.startswith("._")) if os.path.isdir(MODEL) else [MODEL]
TLOC = {}
for pth in parts:
    inf, ds = index(pth)
    for k, v in inf.items(): TLOC[k] = (pth, ds, v)
ii, ids = index(IMAT); fi = open(IMAT, "rb")
res = {"revision": REV, "stride": STRIDE, "layers": {}}
for L in LAYERS:
    name = f"blk.{L}.ffn_down_exps.weight"; mpath, mds, (dims, tt, off) = TLOC[name]; assert tt == 7, (name, tt); fm = open(mpath, "rb")
    cols, rows, ne = dims; bpe = rows * cols // 32 * 24
    di, _, doff = ii[name + ".in_sum2"]; ci, _, coff = ii[name + ".counts"]
    fi.seek(ids + doff); ins = np.frombuffer(fi.read(4 * cols * ne), '<f4').reshape(ne, cols)
    fi.seek(ids + coff); cnt = np.frombuffer(fi.read(4 * ne), '<f4')
    oname = f"model.language_model.layers.{L}.mlp.experts.down_proj"; shard = WMAP[oname]; h = header(shard); t = h[oname]
    assert t["dtype"] == "BF16" and t["shape"] == [ne, rows, cols], t
    per = []
    for e in range(0, ne, STRIDE):
        a = h["__base__"] + t["data_offsets"][0] + e * rows * cols * 2
        b = get(BASE + shard, a, rows * cols * 2, os.path.join(CACHE, f"{shard}_{a}.bin"))
        W = (np.frombuffer(b, '<u2').astype(np.uint32) << 16).view(np.float32).reshape(rows, cols)
        fm.seek(mds + off + e * bpe); donor = np.frombuffer(fm.read(bpe), np.uint8)
        w = ins[e] / cnt[e] if cnt[e] > 0 else np.ones(cols, np.float32)
        qi = quant(W, w); qr = quant(W, None)
        D = deq(donor.tobytes(), rows, cols)
        per.append(dict(expert=e, count=float(cnt[e]),
            bytes_identical=bool((qi == donor).all()),
            blocks_identical=float((qi.reshape(-1, 24) == donor.reshape(-1, 24)).all(1).mean()),
            blocks_identical_no_imatrix=float((qr.reshape(-1, 24) == donor.reshape(-1, 24)).all(1).mean()),
            donor_rel_err=rel(D, W), requant_imatrix_rel_err=rel(deq(qi.tobytes(), rows, cols), W),
            requant_no_imatrix_rel_err=rel(deq(qr.tobytes(), rows, cols), W)))
        print(L, json.dumps(per[-1]), flush=True)
    k = [x for x in per[0] if x not in ("expert", "count", "bytes_identical")]
    res["layers"][L] = {"experts": per, "experts_bytes_identical": sum(x["bytes_identical"] for x in per), "n": len(per),
                        "mean": {x: float(np.mean([p[x] for p in per])) for x in k}}
res["bytes_fetched"] = fetched[0]
json.dump(res, open(OUT, "w"), indent=1)
print("SUMMARY", json.dumps({L: {"identical": v["experts_bytes_identical"], "n": v["n"], **v["mean"]} for L, v in res["layers"].items()}), "fetched", fetched[0])
