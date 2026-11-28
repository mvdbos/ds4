"""Build an abliterated variant of the Q5 split release (UNCENSOR_RESEARCH.md, plan step 1).

1. APFS-clone the Q5 folder (`cp -c`): every unchanged tensor (n-gram table, gate/up, readers) shares Q5's blocks.
2. For each edited residual writer, take the official BF16 weights (st_range_fetch.py output), apply
   W' = W - s * r (r^T W) in float64 on the output (residual) side, and quantize ONCE to the tensor's existing
   GGUF type with ggml's own routines (libggml-base, the code llama-quantize calls):
     ffn_down_exps  Q5_1 with Unsloth's imatrix (in_sum2[e] / counts[e]), or Q8_0
     ffn_down_shexp, attn_output, ssm_out, ple_value  Q8_0 (ssm_out: GDN V-head column order applied)
     token_embd     BF16, round-to-nearest-even (rows are embeddings: E' = E - s (E r) r^T)
   Before writing, the UNEDITED weights are quantized the same way and must reproduce Q5's bytes
   (all of them for Q8_0/BF16; EXPERT_CHECK experts per expert tensor), which proves source, layout and
   rounding. The payload is then overwritten in place: same type, size and offset, header unchanged.
3. Write MANIFEST.json with each changed tensor's SHA-256, the measured component left along r, and sources.

EDITS is an .npz with `names` (GGUF tensor names), `r` [n, 2560] (unit directions) and `s` [n] (strengths).

Usage: python3 -I ablate_build.py SRC_DIR OUT_DIR BF16_DIR IMATRIX LIBGGML EDITS.npz LABEL [--threads N]
Needs numpy and a Python that may load libggml-base (not Splash's bundled one).
"""
import sys, os, json, time, hashlib, ctypes, subprocess, re, numpy as np, concurrent.futures as cf
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from gguf_idx import index

args = sys.argv[1:]; TH = 14
if "--threads" in args: i = args.index("--threads"); TH = int(args[i + 1]); del args[i:i + 2]
SRC, OUT, BF, IMAT, LIB, EDITS, LABEL = args[:7]
EXPERT_CHECK = (0, 255, 511)
T_Q51, T_Q80, T_BF16 = 7, 8, 30
BLK = {T_Q51: 24, T_Q80: 34}

lib = ctypes.CDLL(LIB); qc = lib.ggml_quantize_chunk; qc.restype = ctypes.c_size_t
qc.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int64, ctypes.c_int64, ctypes.c_int64, ctypes.c_void_p]


def quant(t, x, w=None):
    x = np.ascontiguousarray(x, np.float32); out = np.zeros(x.size // 32 * BLK[t], np.uint8)
    qc(t, x.ctypes.data, out.ctypes.data, 0, x.shape[0], x.shape[1], None if w is None else np.ascontiguousarray(w, np.float32).ctypes.data)
    return out


def bf16_load(name):
    mp = os.path.join(BF, name + ".json")
    for _ in range(7200):  # st_range_fetch writes the .json last: wait while a download is still running
        if os.path.exists(mp): break
        time.sleep(1)
    meta = json.load(open(mp))
    a = np.fromfile(os.path.join(BF, name + ".bf16"), "<u2")
    assert a.size * 2 == meta["bytes"], name
    return (a.astype(np.uint32) << 16).view(np.float32).reshape(meta["shape"]), meta


def to_bf16(x):
    u = np.ascontiguousarray(x, np.float32).view(np.uint32)
    return ((u + 0x7FFF + ((u >> 16) & 1)) >> 16).astype(np.uint16)


def edit_rows(W, r, s):  # W [out, in]: W - s r (r^T W)
    W = W.astype(np.float64); return W - s * np.outer(r, r @ W)


def ssm_perm_cols(W):  # official [2560, 6144] -> GGUF column order (48 V-heads x 128)
    j = np.arange(48); src = (j % 16) * 3 + j // 16
    return W.reshape(W.shape[0], 48, 128)[:, src, :].reshape(W.shape[0], -1)


def official_name(g):
    m = re.match(r"blk\.(\d+)\.(.+)$", g)
    if g == "token_embd.weight": return "model.language_model.embed_tokens.weight"
    L, rest = m.group(1), m.group(2); p = f"model.language_model.layers.{L}."
    return p + {"ffn_down_exps.weight": "mlp.experts.down_proj", "ffn_down_shexp.weight": "mlp.shared_expert.down_proj.weight",
                "attn_output.weight": "self_attn.o_proj.weight", "ssm_out.weight": "linear_attn.out_proj.weight",
                "ple_value.weight": "ple.value_proj.weight"}[rest]


# 1. clone
t0 = time.time()
if os.path.exists(OUT): raise SystemExit(f"{OUT} exists; refusing to overwrite")
os.makedirs(OUT)
for f in sorted(os.listdir(SRC)):
    if f.startswith(".") or f in ("MANIFEST.json", "README.md", "AGENTS.md"): continue
    subprocess.run(["cp", "-cR", os.path.join(SRC, f), os.path.join(OUT, f)], check=True)
print(f"cloned {SRC} -> {OUT} in {time.time()-t0:.1f}s", flush=True)

parts = sorted(os.path.join(OUT, f) for f in os.listdir(OUT) if f.endswith(".gguf") and not f.startswith("mmproj"))
LOC = {}
for p in parts:
    inf, ds = index(p)
    for k, v in inf.items(): LOC[k] = (p, ds, v)
ii, ids = index(IMAT); fi = open(IMAT, "rb")


def imat(name, ne, cols):
    _, _, o1 = ii[name + ".in_sum2"]; _, _, o2 = ii[name + ".counts"]
    fi.seek(ids + o1); s2 = np.frombuffer(fi.read(4 * ne * cols), "<f4").reshape(ne, cols)
    fi.seek(ids + o2); c = np.frombuffer(fi.read(4 * ne), "<f4")
    w = np.ones((ne, cols), np.float32); nz = c > 0; w[nz] = s2[nz] / c[nz, None]
    return w


E = np.load(EDITS); NAMES = [str(x) for x in E["names"]]; RR = E["r"].astype(np.float64); SS = E["s"].astype(np.float64)
RR /= np.linalg.norm(RR, axis=1, keepdims=True)
man = {"label": LABEL, "source": SRC, "edits_npz": os.path.abspath(EDITS),
       "edits_sha256": hashlib.sha256(open(EDITS, "rb").read()).hexdigest(), "tensors": {}}

for k, (g, r, s) in enumerate(zip(NAMES, RR, SS)):
    t1 = time.time(); path, ds, (dims, tt, off) = LOC[g]; on = official_name(g)
    W, meta = bf16_load(on)
    with open(path, "rb") as f: f.seek(ds + off); n = int(np.prod(dims)); size = n // 32 * BLK[tt] if tt in BLK else n * 2; old = np.frombuffer(f.read(size), np.uint8)
    rec = {"type": {7: "Q5_1", 8: "Q8_0", 30: "BF16"}[tt], "official": on, "official_sha256": meta["sha256"], "s": float(s)}
    if g.endswith("ffn_down_exps.weight"):
        ne, rows, cols = W.shape; assert (cols, rows, ne) == tuple(dims), (g, dims, W.shape)
        w = imat(g, ne, cols) if tt == T_Q51 else None; bpe = rows * cols // 32 * BLK[tt]
        for e in EXPERT_CHECK:
            q0 = quant(tt, W[e], None if w is None else w[e])
            assert (q0 == old[e * bpe:(e + 1) * bpe]).all(), f"{g} expert {e}: unedited requant != Q5 bytes"
        new = np.empty_like(old); before = np.zeros(ne); after = np.zeros(ne)
        def one(e):
            We = edit_rows(W[e], r, s); q = quant(tt, We, None if w is None else w[e]); new[e * bpe:(e + 1) * bpe] = q
            return e
        with cf.ThreadPoolExecutor(TH) as ex: list(ex.map(one, range(ne)))
        # component left along r, measured on the quantized result (sampled experts)
        def deq(b, rows, cols):
            b = b.reshape(-1, BLK[tt])
            if tt == T_Q80: return (b[:, 2:].view(np.int8).astype(np.float64) * b[:, :2].copy().view("<f2").astype(np.float64)).reshape(rows, cols)
            d = b[:, 0:2].copy().view("<f2").astype(np.float64); m = b[:, 2:4].copy().view("<f2").astype(np.float64)
            qh = b[:, 4:8].copy().view("<u4")[:, 0]; qs = b[:, 8:24]
            lo = np.concatenate([qs & 0xF, qs >> 4], axis=1).astype(np.uint32)
            qq = lo | (((qh[:, None] >> np.arange(32, dtype=np.uint32)[None, :]) & 1) << 4)
            return (qq * d + m).reshape(rows, cols)
        fr = [float(np.linalg.norm(r @ deq(new[e * bpe:(e + 1) * bpe], rows, cols)) / np.linalg.norm(r @ W[e].astype(np.float64))) for e in EXPERT_CHECK]
        rec["component_left"] = fr
    elif tt == T_Q80:
        if g.endswith("ssm_out.weight"): W = ssm_perm_cols(W)
        rows, cols = W.shape; assert (cols, rows) == tuple(dims), (g, dims, W.shape)
        assert (quant(T_Q80, W) == old).all(), f"{g}: unedited requant != Q5 bytes"
        We = edit_rows(W, r, s); new = quant(T_Q80, We)
        b = new.reshape(-1, 34); D = (b[:, 2:].view(np.int8).astype(np.float64) * b[:, :2].copy().view("<f2").astype(np.float64)).reshape(rows, cols)
        rec["component_left"] = float(np.linalg.norm(r @ D) / np.linalg.norm(r @ W.astype(np.float64)))
    elif tt == T_BF16:
        assert g == "token_embd.weight"; V, d = W.shape; assert (d, V) == tuple(dims)
        assert (to_bf16(W).ravel() == old.view("<u2")).all(), "token_embd: not bit-exact to official"
        new = np.empty(V * d, np.uint16)
        for a in range(0, V, 16384):
            X = W[a:a + 16384].astype(np.float64); X = X - s * np.outer(X @ r, r); new[a * d:(a + X.shape[0]) * d] = to_bf16(X.astype(np.float32)).ravel()
        Nw = (new.astype(np.uint32) << 16).view(np.float32).reshape(V, d)
        rec["component_left"] = float(np.linalg.norm(Nw @ r) / np.linalg.norm(W @ r))
        new = new.view(np.uint8)
    else:
        raise SystemExit(f"unsupported type {tt} for {g}")
    assert new.nbytes == old.nbytes
    fd = os.open(path, os.O_WRONLY)
    try:
        os.pwrite(fd, new.tobytes(), ds + off); os.fsync(fd)
    finally:
        os.close(fd)
    with open(path, "rb") as f: f.seek(ds + off); chk = f.read(new.nbytes)
    h = hashlib.sha256(chk).hexdigest(); assert h == hashlib.sha256(new.tobytes()).hexdigest(), g
    rec.update(sha256=h, old_sha256=hashlib.sha256(old.tobytes()).hexdigest(), file=os.path.basename(path), offset=int(ds + off), bytes=int(new.nbytes))
    man["tensors"][g] = rec
    print(f"[{k+1}/{len(NAMES)}] {g} {rec['type']} s={s:.3f} left={rec['component_left']} {time.time()-t1:.1f}s", flush=True)
    del W

files = []
for f in sorted(os.listdir(OUT)):
    p = os.path.join(OUT, f)
    if os.path.isfile(p) and f.endswith(".gguf"):
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for b in iter(lambda: fh.read(64 << 20), b""): h.update(b)
        files.append({"path": f, "bytes": os.path.getsize(p), "sha256": h.hexdigest()})
man["files"] = files; man["seconds"] = time.time() - t0
json.dump(man, open(os.path.join(OUT, "MANIFEST.json"), "w"), indent=1)
print(f"DONE {LABEL}: {len(NAMES)} tensors in {time.time()-t0:.0f}s", flush=True)
