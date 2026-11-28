"""Build a Splash hybrid candidate GGUF (QWEN38_SPLASH_HYBRID_PLAN.md, Build).

1. APFS-clone the baseline (`cp -c`): unchanged tensors share the baseline's blocks.
2. F (every candidate): the 24 trunk indexer Q/K projections get the donor's BF16 values widened exactly
   to F32, and the 96 injection matrices get the donor's F32 values, in place (same type and size).
3. Recipe tensors: the donor's payload, copied byte for byte, is appended after the end of file, 32-byte
   aligned. The header's type and offset fields are rewritten in place; the header length is unchanged.
   The old payloads stay behind as unused gaps.
4. Write a manifest with every changed tensor's source, type, shape, offset, bytes and SHA-256. Each
   payload is hashed as it is read from the donor and again after it is written.

Usage: python3 -I build_candidate.py BASELINE DONOR_DIR OUT_GGUF RECIPE MANIFEST_JSON
RECIPE: C | A | A_nol2 | F
"""
import glob, hashlib, json, os, re, struct, subprocess, sys, time

BASE, DONOR, OUT, RECIPE, MANIFEST = sys.argv[1:6]
TYPES = {"Q4_K": 12, "Q5_K": 13, "Q6_K": 14, "Q8_0": 8, "Q5_1": 7, "MXFP4": 39, "F32": 0, "BF16": 30}
NAME = {v: k for k, v in TYPES.items()}
BLK = {7: (32, 24), 8: (32, 34), 12: (256, 144), 13: (256, 176), 14: (256, 210), 39: (32, 17), 0: (1, 4), 30: (1, 2)}
Q8_DOWN = {2, 4, 30, 46, 47}
SZ = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
CHUNK = 64 << 20


def want(name):
    m = re.match(r"blk\.(\d+)\.ffn_(gate|up|down)_exps\.weight$", name)
    if not m or int(m.group(1)) > 47: return None
    L, fam = int(m.group(1)), m.group(2)
    down = "Q8_0" if L in Q8_DOWN else "Q5_1"
    gu = "Q6_K" if L == 2 else "Q5_K"
    if RECIPE == "C": return down if fam == "down" else gu
    if RECIPE == "A": return down if fam == "down" else ("Q6_K" if L == 2 else None)
    if RECIPE == "A_nol2": return down if fam == "down" else None
    if RECIPE == "F": return None
    raise SystemExit("unknown recipe " + RECIPE)


def parse(path, limit=64 << 20):
    buf = open(path, "rb").read(limit); pos = [8]

    def rd(fmt):
        v = struct.unpack_from("<" + fmt, buf, pos[0]); pos[0] += struct.calcsize("<" + fmt); return v

    def rs():
        (n,) = rd("Q"); s = bytes(buf[pos[0]:pos[0] + n]).decode(); pos[0] += n; return s
    nt, nkv = rd("QQ"); align = 32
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
        name = rs(); (nd,) = rd("I"); dims = rd("Q" * nd); tpos = pos[0]; (tt,) = rd("I"); (off,) = rd("Q")
        ts[name] = {"dims": dims, "type": tt, "offset": off, "field_pos": tpos}
    data0 = (pos[0] + align - 1) // align * align
    return ts, data0, align, bytes(buf[:data0])


def nbytes(dims, t):
    n = 1
    for d in dims: n *= d
    be, bb = BLK[t]; assert dims[0] % be == 0; return n // be * bb


t_start = time.time()
BT, BD, ALIGN, HEADER = parse(BASE)
base_size = os.path.getsize(BASE)
donor = {}
for p in sorted(glob.glob(os.path.join(DONOR, "Q5-PLE8", "Qwen3.8-Flash-Next-Splash-Q5_K_M-0000[1-7]-of-00008.gguf"))):
    ts, d0, _, _ = parse(p)
    for n, v in ts.items(): donor[n] = dict(v, path=p, data0=d0)

if os.path.exists(OUT): raise SystemExit(f"{OUT} exists; refusing to overwrite")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
subprocess.run(["cp", "-c", BASE, OUT], check=True)  # APFS clone

changes, header = [], bytearray(HEADER)
end = base_size - BD
cursor = (end + ALIGN - 1) // ALIGN * ALIGN


def copy_payload(src, src_off, n, dst, dst_off):
    h = hashlib.sha256()
    with open(src, "rb") as fi:
        fi.seek(src_off); dst.seek(dst_off); left = n
        while left:
            b = fi.read(min(CHUNK, left)); h.update(b); dst.write(b); left -= len(b)
    return h.hexdigest()


with open(OUT, "r+b") as fo:
    # F: indexers (BF16 -> F32, exact) and injection matrices (F32 copy), in place.
    for name in sorted(BT):
        is_idx = re.match(r"blk\.(\d+)\.indexer\.(q|k)_proj\.weight$", name) and int(name.split(".")[1]) <= 47
        is_inj = re.match(r"blk\.(\d+)\.hc_(attn|ffn)_inject\.weight$", name) and int(name.split(".")[1]) <= 47
        if not (is_idx or is_inj): continue
        b, d = BT[name], donor[name]
        assert b["dims"] == d["dims"] and b["type"] == TYPES["F32"], (name, b, d)
        n_el = 1
        for x in b["dims"]: n_el *= x
        with open(d["path"], "rb") as fi:
            fi.seek(d["data0"] + d["offset"]); raw = fi.read(nbytes(d["dims"], d["type"]))
        if d["type"] == TYPES["BF16"]:
            out = bytearray(4 * n_el); out[2::4] = raw[0::2]; out[3::4] = raw[1::2]; payload = bytes(out)
        else:
            assert d["type"] == TYPES["F32"], (name, d["type"]); payload = raw
        assert len(payload) == nbytes(b["dims"], b["type"])
        fo.seek(BD + b["offset"]); fo.write(payload)
        changes.append({"tensor": name, "kind": "fidelity_in_place", "source": os.path.basename(d["path"]), "source_type": NAME[d["type"]],
                        "type": "F32", "dims": b["dims"], "offset": b["offset"], "bytes": len(payload),
                        "sha256": hashlib.sha256(payload).hexdigest()})
    # Recipe tensors: append donor payloads, re-point header.
    for name in sorted(BT, key=lambda n: BT[n]["offset"]):
        w = want(name)
        if not w: continue
        b, d = BT[name], donor[name]
        assert b["dims"] == d["dims"], (name, b["dims"], d["dims"])
        assert d["type"] == TYPES[w], (name, "donor has", NAME.get(d["type"], d["type"]), "recipe wants", w)
        n = nbytes(d["dims"], d["type"])
        digest = copy_payload(d["path"], d["data0"] + d["offset"], n, fo, BD + cursor)
        struct.pack_into("<IQ", header, b["field_pos"], d["type"], cursor)
        changes.append({"tensor": name, "kind": "appended", "source": os.path.basename(d["path"]), "from_type": NAME[b["type"]], "type": w,
                        "dims": b["dims"], "offset": cursor, "bytes": n, "sha256": digest})
        cursor = (cursor + n + ALIGN - 1) // ALIGN * ALIGN
    fo.seek(0); fo.write(header)
    fo.flush(); os.fsync(fo.fileno())

# Read-back check of every written payload.
bad = []
with open(OUT, "rb") as f:
    for c in changes:
        f.seek(BD + c["offset"]); h = hashlib.sha256(); left = c["bytes"]
        while left:
            b = f.read(min(CHUNK, left)); h.update(b); left -= len(b)
        if h.hexdigest() != c["sha256"]: bad.append(c["tensor"])
summary = {"recipe": RECIPE, "baseline": BASE, "baseline_bytes": base_size, "candidate": OUT, "candidate_bytes": os.path.getsize(OUT),
           "appended_bytes": sum(c["bytes"] for c in changes if c["kind"] == "appended"),
           "fidelity_tensors": sum(1 for c in changes if c["kind"] == "fidelity_in_place"),
           "appended_tensors": sum(1 for c in changes if c["kind"] == "appended"), "readback_failures": bad,
           "header_bytes": BD, "seconds": round(time.time() - t_start, 1), "changes": changes}
json.dump(summary, open(MANIFEST, "w"), indent=1)
print(json.dumps({k: v for k, v in summary.items() if k != "changes"}, indent=1))
sys.exit(1 if bad else 0)
