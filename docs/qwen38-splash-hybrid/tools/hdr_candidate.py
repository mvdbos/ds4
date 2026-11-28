"""Write a header-only candidate GGUF: the baseline header with chosen expert tensors retyped and
re-pointed to payloads appended after the baseline's last tensor (old payloads become unused gaps).

Usage: python3 -I hdr_candidate.py BASELINE_GGUF OUT_GGUF RECIPE
RECIPE: A | B | C | A_nol2 | D
Prints the appended bytes and the layout summary as JSON.
"""
import json, struct, sys

BASE, OUT, RECIPE = sys.argv[1], sys.argv[2], sys.argv[3]
T = {"Q4_K": 12, "Q5_K": 13, "Q6_K": 14, "Q8_0": 8, "Q5_1": 7, "MXFP4": 39}
BLK = {7: (32, 24), 8: (32, 34), 12: (256, 144), 13: (256, 176), 14: (256, 210), 39: (32, 17)}
Q8_DOWN = {2, 4, 30, 46, 47}


def recipe(name):
    import re
    m = re.match(r"blk\.(\d+)\.ffn_(gate|up|down)_exps\.weight$", name)
    if not m: return None
    L, fam = int(m.group(1)), m.group(2)
    if L > 47: return None
    down = "Q8_0" if L in Q8_DOWN else "Q5_1"
    gu = "Q6_K" if L == 2 else "Q5_K"
    if RECIPE == "A": return down if fam == "down" else ("Q6_K" if L == 2 else None)
    if RECIPE == "A_nol2": return down if fam == "down" else None
    if RECIPE == "B": return gu if fam != "down" else None
    if RECIPE == "C": return down if fam == "down" else gu
    if RECIPE == "D": return "Q8_0" if fam == "down" and L in Q8_DOWN else None
    raise SystemExit("unknown recipe")


buf = bytearray(open(BASE, "rb").read(16 << 20))
pos = 8
nt, nkv = struct.unpack_from("<QQ", buf, pos); pos += 16
SZ = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
align = 32


def rs():
    global pos
    (n,) = struct.unpack_from("<Q", buf, pos); pos += 8; s = bytes(buf[pos:pos + n]).decode(); pos += n; return s


for _ in range(nkv):
    k = rs(); (t,) = struct.unpack_from("<I", buf, pos); pos += 4
    if t == 8: rs()
    elif t == 9:
        (et,) = struct.unpack_from("<I", buf, pos); (n,) = struct.unpack_from("<Q", buf, pos + 4); pos += 12
        if et == 8:
            for _ in range(n): rs()
        else: pos += SZ[et] * n
    else:
        if k == "general.alignment": align = struct.unpack_from("<I", buf, pos)[0]
        pos += SZ[t]
infos = []
for _ in range(nt):
    name = rs(); (nd,) = struct.unpack_from("<I", buf, pos); pos += 4
    dims = struct.unpack_from("<" + "Q" * nd, buf, pos); pos += 8 * nd
    tpos = pos; (tt,) = struct.unpack_from("<I", buf, pos); (off,) = struct.unpack_from("<Q", buf, pos + 4); pos += 12
    infos.append((name, dims, tt, off, tpos))
hdr_end = pos
data0 = (hdr_end + align - 1) // align * align
fsize = open(BASE, "rb").seek(0, 2)
end = fsize - data0  # data bytes; appended payloads start at the next aligned offset
cursor = (end + align - 1) // align * align
changed, appended = [], 0
for name, dims, tt, off, tpos in infos:
    nt_ = recipe(name)
    if not nt_: continue
    t = T[nt_]
    if t == tt: continue
    be, bb = BLK[t]
    n = 1
    for d in dims: n *= d
    assert dims[0] % be == 0, (name, dims)
    nbytes = n // be * bb
    struct.pack_into("<IQ", buf, tpos, t, cursor)
    changed.append({"tensor": name, "from": tt, "to": nt_, "offset": cursor, "bytes": nbytes})
    appended += nbytes
    cursor = (cursor + nbytes + align - 1) // align * align
with open(OUT, "wb") as f:
    f.write(buf[:data0])
print(json.dumps({"recipe": RECIPE, "changed": len(changed), "appended_bytes": appended, "appended_GiB": round(appended / 2**30, 3),
                  "baseline_file_bytes": fsize, "candidate_file_bytes": data0 + cursor, "header_bytes": data0}))
json.dump(changed, open(OUT + ".manifest.json", "w"), indent=0)
