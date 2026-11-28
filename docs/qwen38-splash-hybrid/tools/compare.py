"""Compare local Splash baseline tensors with the donor (Unsloth Q5-PLE8) via HTTP range reads.

Pure Python (no numpy). Usage: python3 -I compare.py LOCAL_GGUF HF_HDR_DIR OUT_JSON
"""
import json, math, os, struct, sys, urllib.request

LOCAL, HDRDIR, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
REV = "e20868ef27d5c2ecd19fe66e7403b2e7d8249f50"
BASE = f"https://huggingface.co/Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF/resolve/{REV}/Q5-PLE8/"
SHARDS = {i: f"Qwen3.8-Flash-Next-Splash-Q5_K_M-0000{i}-of-00008.gguf" for i in range(1, 8)}
SZ = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}


def parse(buf):
    pos = [0]

    def rd(fmt):
        s = struct.calcsize("<" + fmt); v = struct.unpack_from("<" + fmt, buf, pos[0]); pos[0] += s; return v

    def rs():
        (n,) = rd("Q"); s = bytes(buf[pos[0]:pos[0] + n]).decode("utf-8", "replace"); pos[0] += n; return s

    pos[0] = 8; nt, nkv = rd("QQ"); align = 32
    for _ in range(nkv):
        k = rs(); (t,) = rd("I")
        if t == 8: rs()
        elif t == 9:
            (et,) = rd("I"); (n,) = rd("Q")
            if et == 8:
                for _ in range(n): rs()
            else: pos[0] += SZ[et] * n
        else:
            v = struct.unpack_from("<" + {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}[t], buf, pos[0])[0]
            pos[0] += SZ[t]
            if k == "general.alignment": align = v
    ts = {}
    for _ in range(nt):
        name = rs(); (nd,) = rd("I"); dims = rd("Q" * nd); (tt,) = rd("I"); (off,) = rd("Q")
        ts[name] = (dims, tt, off)
    data0 = (pos[0] + align - 1) // align * align
    return ts, data0


with open(LOCAL, "rb") as f:
    head = f.read(16 << 20)
LT, LD = parse(head)
DT = {}
for i in SHARDS:
    ts, d0 = parse(open(os.path.join(HDRDIR, f"hdr{i}.bin"), "rb").read())
    for n, v in ts.items(): DT[n] = (i, d0) + v

CACHE = os.path.join(HDRDIR, "ranges"); os.makedirs(CACHE, exist_ok=True)
fetched = [0]


def donor_bytes(name, start, length):
    shard, d0, dims, tt, off = DT[name]
    a = d0 + off + start
    cp = os.path.join(CACHE, f"{shard}_{a}_{length}.bin")
    if os.path.exists(cp): return open(cp, "rb").read()
    req = urllib.request.Request(BASE + SHARDS[shard], headers={"Range": f"bytes={a}-{a + length - 1}", "User-Agent": "gguf-range-reader"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r: data = r.read()
            if len(data) == length: break
        except Exception as e:  # retry transient errors
            err = e
    else:
        raise RuntimeError(f"range read failed for {name}: {err}")
    fetched[0] += length
    open(cp, "wb").write(data); return data


def local_bytes(name, start, length):
    dims, tt, off = LT[name]
    with open(LOCAL, "rb") as f:
        f.seek(LD + off + start); return f.read(length)


def h(b, o): return struct.unpack_from("<e", b, o)[0]

MXV = [0, 1, 2, 3, 4, 6, 8, 12, 0, -1, -2, -3, -4, -6, -8, -12]


def deq(tt, b, n):
    out = []
    if tt == 0: return list(struct.unpack_from(f"<{n}f", b, 0))
    if tt == 30: return [struct.unpack("<f", b"\0\0" + b[2 * i:2 * i + 2])[0] for i in range(n)]
    if tt == 39:  # MXFP4: e8m0 + 16 bytes
        for o in range(0, len(b), 17):
            e = b[o]; d = 2.0 ** (e - 128) if e else 2.0 ** -128
            qs = b[o + 1:o + 17]
            out += [MXV[q & 15] * d for q in qs] + [MXV[q >> 4] * d for q in qs]
        return out[:n]
    if tt == 8:
        for o in range(0, len(b), 34):
            d = h(b, o); out += [d * x for x in struct.unpack_from("<32b", b, o + 2)]
        return out[:n]
    if tt == 7:  # Q5_1
        for o in range(0, len(b), 24):
            d, m = h(b, o), h(b, o + 2); (qh,) = struct.unpack_from("<I", b, o + 4); qs = b[o + 8:o + 24]
            lo = [((qs[j] & 15) | (((qh >> j) & 1) << 4)) * d + m for j in range(16)]
            hi = [((qs[j] >> 4) | (((qh >> (j + 12)) & 0x10))) * d + m for j in range(16)]
            out += lo + hi
        return out[:n]
    if tt in (12, 13):  # Q4_K / Q5_K
        bs = 144 if tt == 12 else 176
        for o in range(0, len(b), bs):
            d, dmin = h(b, o), h(b, o + 2); sc = b[o + 4:o + 16]
            if tt == 13: qh = b[o + 16:o + 48]; ql = b[o + 48:o + 176]
            else: ql = b[o + 16:o + 144]

            def gs(j):
                if j < 4: return sc[j] & 63, sc[j + 4] & 63
                return (sc[j + 4] & 15) | ((sc[j - 4] >> 6) << 4), (sc[j + 4] >> 4) | ((sc[j] >> 6) << 4)
            u1, u2 = 1, 2
            for c in range(4):
                s1, m1 = gs(2 * c); s2, m2 = gs(2 * c + 1); q = ql[32 * c:32 * c + 32]
                if tt == 12:
                    out += [d * s1 * (x & 15) - dmin * m1 for x in q]
                    out += [d * s2 * (x >> 4) - dmin * m2 for x in q]
                else:
                    out += [d * s1 * ((q[l] & 15) + (16 if qh[l] & u1 else 0)) - dmin * m1 for l in range(32)]
                    out += [d * s2 * ((q[l] >> 4) + (16 if qh[l] & u2 else 0)) - dmin * m2 for l in range(32)]
                    u1 <<= 2; u2 <<= 2
        return out[:n]
    if tt == 14:  # Q6_K: ql[128] qh[64] scales[16] d
        for o in range(0, len(b), 210):
            ql, qh = b[o:o + 128], b[o + 128:o + 192]; scs = struct.unpack_from("<16b", b, o + 192); d = h(b, o + 208)
            y = [0.0] * 256
            for half in range(2):
                L, Hh, S, Y = ql[64 * half:], qh[32 * half:], scs[8 * half:], 128 * half
                for l in range(32):
                    isx = l // 16
                    q1 = ((L[l] & 15) | (((Hh[l] >> 0) & 3) << 4)) - 32
                    q2 = ((L[l + 32] & 15) | (((Hh[l] >> 2) & 3) << 4)) - 32
                    q3 = ((L[l] >> 4) | (((Hh[l] >> 4) & 3) << 4)) - 32
                    q4 = ((L[l + 32] >> 4) | (((Hh[l] >> 6) & 3) << 4)) - 32
                    y[Y + l] = d * S[isx] * q1; y[Y + l + 32] = d * S[isx + 2] * q2
                    y[Y + l + 64] = d * S[isx + 4] * q3; y[Y + l + 96] = d * S[isx + 6] * q4
            out += y
        return out[:n]
    raise ValueError(tt)


ROWB = {0: lambda k: 4 * k, 30: lambda k: 2 * k, 39: lambda k: k // 32 * 17, 8: lambda k: k // 32 * 34, 7: lambda k: k // 32 * 24,
        12: lambda k: k // 256 * 144, 13: lambda k: k // 256 * 176, 14: lambda k: k // 256 * 210}


def stats(a, b):
    n = len(a); sab = sum(x * y for x, y in zip(a, b)); saa = sum(x * x for x in a); sbb = sum(y * y for y in b)
    d = [x - y for x, y in zip(a, b)]
    return {"n": n, "cos": sab / math.sqrt(saa * sbb) if saa and sbb else None, "ls_scale_local_over_donor": sab / sbb if sbb else None,
            "rel_rms_diff": math.sqrt(sum(x * x for x in d) / saa) if saa else None, "max_abs_diff": max(abs(x) for x in d),
            "exact_equal": sum(1 for x, y in zip(a, b) if x == y)}


res = {"inject": {}, "indexer": {}, "experts": {}}
# 1. injection matrices: whole tensors, F32 both sides
for L in range(48):
    for k in ("attn", "ffn"):
        n = f"blk.{L}.hc_{k}_inject.weight"; cnt = 10240 * 4
        a = deq(LT[n][1], local_bytes(n, 0, ROWB[LT[n][1]](cnt)), cnt)
        b = deq(DT[n][3], donor_bytes(n, 0, ROWB[DT[n][3]](cnt)), cnt)
        res["inject"][n] = stats(a, b)
# 2. indexers: whole tensors (local F32 widened from Q8_0, donor BF16)
for L in range(3, 48, 4):
    for k, rows in (("q", 512), ("k", 128)):
        n = f"blk.{L}.indexer.{k}_proj.weight"; cnt = 2560 * rows
        a = deq(LT[n][1], local_bytes(n, 0, ROWB[LT[n][1]](cnt)), cnt)
        b = deq(DT[n][3], donor_bytes(n, 0, ROWB[DT[n][3]](cnt)), cnt)
        st = stats(a, b)
        # also: does local equal the Q8_0 of the donor BF16? per-32 block max |diff| relative to block max |x|
        blk = [max(abs(x - y) for x, y in zip(a[i:i + 32], b[i:i + 32])) / (max(abs(y) for y in b[i:i + 32]) or 1) for i in range(0, cnt, 32)]
        st["max_blockrel_diff"] = max(blk); st["mean_blockrel_diff"] = sum(blk) / len(blk)
        res["indexer"][n] = st
# 3. expert slices: a few experts x 32 rows per sampled layer/family
for L in (0, 2, 4, 17, 30, 47):
    for fam, K, R in (("gate", 2560, 640), ("up", 2560, 640), ("down", 640, 2560)):
        n = f"blk.{L}.ffn_{fam}_exps.weight"
        for e in (0, 211, 511):
            for r0 in (0, R - 32):
                lt, dt = LT[n][1], DT[n][3]
                a = deq(lt, local_bytes(n, (e * R + r0) * ROWB[lt](K), 32 * ROWB[lt](K)), 32 * K)
                b = deq(dt, donor_bytes(n, (e * R + r0) * ROWB[dt](K), 32 * ROWB[dt](K)), 32 * K)
                res["experts"][f"{n}#e{e}r{r0}"] = dict(stats(a, b), local_type=lt, donor_type=dt)
        # control: local expert e vs donor expert e+1 (should be uncorrelated if ordering test is meaningful)
        lt, dt = LT[n][1], DT[n][3]
        a = deq(lt, local_bytes(n, 0, 32 * ROWB[lt](K)), 32 * K)
        b = deq(dt, donor_bytes(n, R * ROWB[dt](K), 32 * ROWB[dt](K)), 32 * K)
        res["experts"][f"{n}#control_e0_vs_e1"] = stats(a, b)
res["donor_bytes_fetched"] = fetched[0]
json.dump(res, open(OUT, "w"), indent=1)
print("done, fetched MiB", fetched[0] / 2**20)
