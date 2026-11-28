"""Are the deployed model's non-expert residual writers exact to official BF16? (UNCENSOR_RESEARCH.md, plan step 0b)

For the first ROWS output rows of one tensor per writer family, range-read official BF16 and compare with the
deployed GGUF: BF16 tensors bit for bit; Q8_0 tensors against ggml's Q8_0 of the official rows (byte equality),
plus relative RMS error and cosine of the dequantized rows (catches a column permutation, e.g. GDN V-head order).

Usage: python3 -I writer_exactness_probe.py TOOLS_DIR MODEL_GGUF_OR_PARTS_DIR LIBGGML_BASE CACHE_DIR OUT_JSON [ROWS=16]
"""
import sys, os, json, struct, ctypes, urllib.request, numpy as np
sys.path.insert(0, sys.argv[1]); from gguf_idx import index
MODEL, LIB, CACHE, OUT = sys.argv[2:6]; ROWS = int(sys.argv[6]) if len(sys.argv) > 6 else 16
REV = "de4b8e4d43b917e7706784d8bb445c9af86a3540"; BASE = f"https://huggingface.co/Qwen/Qwen3.8-Flash-Next/resolve/{REV}/"
UA = {"User-Agent": "safetensors-range-reader"}
def get(url, a, n):
    cp = os.path.join(CACHE, url.rsplit("/", 1)[1] + f"_{a}_{n}.bin")
    if os.path.exists(cp): return open(cp, "rb").read()
    with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, "Range": f"bytes={a}-{a+n-1}"}), timeout=300) as r: b = r.read()
    assert len(b) == n; open(cp, "wb").write(b); return b
WMAP = json.load(open(os.path.join(CACHE, "index.json")))["weight_map"]
def header(shard):
    cp = os.path.join(CACHE, shard + ".hdr.json")
    if os.path.exists(cp): return json.load(open(cp))
    (n,) = struct.unpack("<Q", get(BASE + shard, 0, 8)); h = json.loads(get(BASE + shard, 8, n)); h["__base__"] = 8 + n
    json.dump(h, open(cp, "w")); return h
parts = sorted(os.path.join(MODEL, f) for f in os.listdir(MODEL) if f.endswith(".gguf") and not f.startswith(("._", "mmproj"))) if os.path.isdir(MODEL) else [MODEL]
TLOC = {}
for p in parts:
    inf, ds = index(p)
    for k, v in inf.items(): TLOC[k] = (p, ds, v)
lib = ctypes.CDLL(LIB); q = lib.ggml_quantize_chunk; q.restype = ctypes.c_size_t
q.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int64, ctypes.c_int64, ctypes.c_int64, ctypes.c_void_p]
def q8(x):
    x = np.ascontiguousarray(x, np.float32); o = np.zeros(x.size // 32 * 34, np.uint8); q(8, x.ctypes.data, o.ctypes.data, 0, x.shape[0], x.shape[1], None); return o
def dq8(raw, rows, cols):
    b = np.frombuffer(raw, np.uint8).reshape(-1, 34); d = b[:, :2].copy().view('<f2').astype(np.float32)
    return (b[:, 2:].view(np.int8).astype(np.float32) * d).reshape(rows, cols)
PAIRS = [("token_embd.weight", "model.language_model.embed_tokens.weight"),
         ("blk.0.ssm_out.weight", "model.language_model.layers.0.linear_attn.out_proj.weight"),
         ("blk.3.attn_output.weight", "model.language_model.layers.3.self_attn.o_proj.weight"),
         ("blk.0.ffn_down_shexp.weight", "model.language_model.layers.0.mlp.shared_expert.down_proj.weight"),
         ("blk.1.ple_value.weight", "model.language_model.layers.1.ple.value_proj.weight")]
res = {}
for gname, oname in PAIRS:
    path, ds, (dims, tt, off) = TLOC[gname]; cols = dims[0]
    shard = WMAP[oname]; h = header(shard); t = h[oname]; assert t["dtype"] == "BF16" and t["shape"][1] == cols, (t, dims)
    b = get(BASE + shard, h["__base__"] + t["data_offsets"][0], ROWS * cols * 2)
    W = (np.frombuffer(b, '<u2').astype(np.uint32) << 16).view(np.float32).reshape(ROWS, cols)
    f = open(path, "rb")
    if tt == 30:  # BF16
        f.seek(ds + off); L = np.frombuffer(f.read(ROWS * cols * 2), '<u2')
        r = dict(type="BF16", bit_exact=bool((L == np.frombuffer(b, '<u2')).all()))
        Ld = (L.astype(np.uint32) << 16).view(np.float32).reshape(ROWS, cols)
    else:
        assert tt == 8, (gname, tt); f.seek(ds + off); raw = f.read(ROWS * cols // 32 * 34)
        r = dict(type="Q8_0", bytes_equal_q8_0_of_official=bool((q8(W) == np.frombuffer(raw, np.uint8)).all()),
                 blocks_equal=float((q8(W).reshape(-1, 34) == np.frombuffer(raw, np.uint8).reshape(-1, 34)).all(1).mean()))
        Ld = dq8(raw, ROWS, cols)
    r.update(rel_err=float(np.linalg.norm(Ld - W) / np.linalg.norm(W)), cos=float((Ld * W).sum() / np.linalg.norm(Ld) / np.linalg.norm(W)), rows=ROWS, cols=cols)
    res[gname] = r; print(gname, json.dumps(r), flush=True)
json.dump(res, open(OUT, "w"), indent=1)
