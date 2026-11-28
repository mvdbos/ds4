"""Route (a) probe for an abliterated variant (UNCENSOR_RESEARCH.md, section 3).

Per sampled expert of a Q5_1 ffn_down_exps tensor: dequantize, re-quantize unedited with ggml's imatrix
Q5_1 routine (the code llama-quantize calls) to test whether it reproduces the stored bytes, then apply
W' = W - S r r^T W (r = AtomicChat's 2560-d direction) and measure the error the second rounding adds.

Usage: python3 -I q51_requant_probe.py TOOLS_DIR MODEL_GGUF IMATRIX_GGUF DIRECTION_F32 LIBGGML_BASE [S=1.25]
Needs numpy, and a Python whose code signature lets it load libggml-base (not Splash's bundled one).
"""
import sys, ctypes, json, numpy as np
sys.path.insert(0, sys.argv[1]); from gguf_idx import index
MODEL, IMAT, DIRF, LIB = sys.argv[2:6]
r = np.fromfile(DIRF, dtype='<f4').astype(np.float64); r /= np.linalg.norm(r)
lib = ctypes.CDLL(LIB)
lib.ggml_quantize_chunk.restype = ctypes.c_size_t
lib.ggml_quantize_chunk.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int64, ctypes.c_int64, ctypes.c_int64, ctypes.c_void_p]
Q51 = 7
mi, mds = index(MODEL); ii, ids = index(IMAT)
fm = open(MODEL, 'rb'); fi = open(IMAT, 'rb')
def read_f32(info, ds, f, n):
    dims, tt, off = info; f.seek(ds+off); return np.frombuffer(f.read(4*n), dtype='<f4')
def deq(raw, rows, cols):
    b = np.frombuffer(raw, dtype=np.uint8).reshape(rows*cols//32, 24)
    d = b[:, 0:2].copy().view('<f2').astype(np.float32); m = b[:, 2:4].copy().view('<f2').astype(np.float32)
    qh = b[:, 4:8].copy().view('<u4')[:, 0]; qs = b[:, 8:24]
    lo = np.concatenate([qs & 0xF, qs >> 4], axis=1).astype(np.uint32)
    hb = ((qh[:, None] >> np.arange(32, dtype=np.uint32)[None, :]) & 1)
    q = lo | (hb << 4)
    return (q * d + m).reshape(rows, cols).astype(np.float32), q
def quant(x, imat):
    x = np.ascontiguousarray(x, dtype=np.float32); rows, cols = x.shape
    out = np.zeros(rows*cols//32*24, dtype=np.uint8)
    lib.ggml_quantize_chunk(Q51, x.ctypes.data, out.ctypes.data, 0, rows, cols, None if imat is None else np.ascontiguousarray(imat, dtype=np.float32).ctypes.data)
    return out.tobytes()
res = []
S = float(sys.argv[6]) if len(sys.argv) > 6 else 1.25
for L in (0, 17, 34, 45):
    name = f"blk.{L}.ffn_down_exps.weight"; dims, tt, off = mi[name]; assert tt == 7, (name, tt)
    cols, rows, ne = dims  # 640, 2560, 512
    bpe = rows*cols//32*24
    ins = read_f32(ii[name+".in_sum2"], ids, fi, cols*ne).reshape(ne, cols)
    cnt = read_f32(ii[name+".counts"], ids, fi, ne)
    for e in (0, 211, 511):
        fm.seek(mds+off+e*bpe); raw = fm.read(bpe)
        W, q = deq(raw, rows, cols)
        imat = ins[e] / max(cnt[e], 1.0)
        both = float(np.mean((q.min(1) == 0) & (q.max(1) == 31)))
        rq_i = np.frombuffer(quant(W, imat), np.uint8).reshape(-1, 24); rq_r = np.frombuffer(quant(W, None), np.uint8).reshape(-1, 24)
        st = np.frombuffer(raw, np.uint8).reshape(-1, 24)
        idem_i = float((rq_i == st).all(1).mean()); idem_r = float((rq_r == st).all(1).mean())
        Wd = W.astype(np.float64); proj = r @ Wd                       # 640-vector
        We = Wd - S*np.outer(r, proj)
        Q_i, _ = deq(quant(We, imat), rows, cols); Q_r, _ = deq(quant(We, None), rows, cols)
        nW = np.linalg.norm(We); wts = np.sqrt(imat)[None, :]
        rec = dict(layer=L, expert=e, count=float(cnt[e]),
                   blocks_with_q0_and_q31=both, requant_unedited_identical_blocks_imatrix=idem_i, requant_unedited_identical_blocks_ref=idem_r,
                   edit_rel_norm=float(np.linalg.norm(We-Wd)/np.linalg.norm(Wd)),
                   requant_rel_err_imatrix=float(np.linalg.norm(Q_i-We)/nW), requant_rel_err_ref=float(np.linalg.norm(Q_r-We)/nW),
                   requant_wrel_err_imatrix=float(np.linalg.norm((Q_i-We)*wts)/np.linalg.norm(We*wts)), requant_wrel_err_ref=float(np.linalg.norm((Q_r-We)*wts)/np.linalg.norm(We*wts)),
                   proj_after_over_before_imatrix=float(np.linalg.norm(r@Q_i)/max(np.linalg.norm(proj),1e-30)), proj_after_target=abs(1-S))
        res.append(rec); print(json.dumps(rec), flush=True)
keys = [k for k in res[0] if k not in ('layer', 'expert', 'count')]
print("MEAN", json.dumps({k: float(np.mean([x[k] for x in res])) for k in keys}))
