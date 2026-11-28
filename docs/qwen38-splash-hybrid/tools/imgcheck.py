import struct, sys, re
f = open(sys.argv[1], "rb")
def rd(fmt): return struct.unpack("<"+fmt, f.read(struct.calcsize("<"+fmt)))
def rs(): (n,) = rd("Q"); return f.read(n).decode("utf-8", "replace")
f.read(4); rd("I"); nt, nkv = rd("QQ")
SZ = {0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}
def rv(t):
    if t == 8: rs(); return
    if t == 9:
        (et,) = rd("I"); (n,) = rd("Q")
        if et == 8:
            for _ in range(n): rs()
        else: f.seek(SZ[et]*n, 1)
        return
    f.seek(SZ[t], 1)
for _ in range(nkv): rs(); (t,) = rd("I"); rv(t)
BPW = {0:32,1:16,8:8.5,12:4.5,13:5.5,14:6.5625,39:4.25,30:16,7:6.0}
tot = 0; groups = {}
for _ in range(nt):
    name = rs(); (nd,) = rd("I"); dims = rd("Q"*nd); (tt,) = rd("I"); rd("Q")
    n = 1
    for d in dims: n *= d
    b = n * BPW[tt] / 8
    if name == "per_layer_token_embd.weight" or name.startswith("blk.48."): continue
    if re.search(r"hc_(attn|ffn)_(down|up)|output_hc_(down|up)", name) and tt == 1: b = n * 8.5 / 8  # Splash loads F16 hc as Q8_0
    g = "experts" if "_exps" in name else "other"
    groups[g] = groups.get(g, 0) + b; tot += b
print({k: round(v/2**30, 3) for k, v in groups.items()}, "total GiB", round(tot/2**30, 3), "bytes", int(tot))
print("status target_weights_bytes", 72849000448, "GiB", round(72849000448/2**30, 3), "diff MiB", round((72849000448 - tot)/2**20, 1))
