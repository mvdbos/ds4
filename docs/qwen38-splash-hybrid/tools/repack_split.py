"""Repack a GGUF with unused payload gaps into a compact llama.cpp-style split GGUF.

build_candidate.py makes C by appending the retyped expert payloads after the end of an APFS clone, so the
deployed file still holds the old, unreferenced payloads (about 67 GB). This tool writes only the
referenced payloads, contiguous and aligned, as NAME-0000K-of-0000N.gguf parts:

- tensors keep the source header's order, except `per_layer_token_embd.weight` (and any tensor named with
  --last), which goes last as in the original llama.cpp/ds4 layout; data order is header order;
- each part holds whole tensors and is at most --max-part-gib (header included), unless one tensor alone
  is larger, in which case that tensor gets a part of its own;
- the first part carries split.no (u16), split.count (u16) and split.tensors.count (i32), followed by
  every source metadata key byte for byte; later parts carry the split keys only, as gguf-split writes;
- every payload and the padding after it are aligned to general.alignment (32).

Subcommands (run with python3 -I):
  inspect SRC                     header summary: tensors, types, sizes, gaps, data order
  plan    SRC NAME [--max-part-gib G] [--last T ...]
  write   SRC OUT_DIR NAME [--max-part-gib G] [--last T ...]
          writes the parts and OUT_DIR/repack.json (the per-tensor SHA-256 of each payload, read from SRC)
  verify  SRC OUT_DIR             re-parses the parts independently: every tensor's name, type, dims and
                                  payload SHA-256 must match SRC (hashed again from SRC); prints each
                                  part's size and whole-file SHA-256 (what HF records as the LFS oid)
"""
import argparse, hashlib, json, os, re, struct, sys, time

# ggml type -> (elements per block, bytes per block)
GGML = {0: ("F32", 1, 4), 1: ("F16", 1, 2), 2: ("Q4_0", 32, 18), 3: ("Q4_1", 32, 20), 6: ("Q5_0", 32, 22),
        7: ("Q5_1", 32, 24), 8: ("Q8_0", 32, 34), 9: ("Q8_1", 32, 36), 10: ("Q2_K", 256, 84), 11: ("Q3_K", 256, 110),
        12: ("Q4_K", 256, 144), 13: ("Q5_K", 256, 176), 14: ("Q6_K", 256, 210), 15: ("Q8_K", 256, 292),
        16: ("IQ2_XXS", 256, 66), 17: ("IQ2_XS", 256, 74), 18: ("IQ3_XXS", 256, 98), 19: ("IQ1_S", 256, 50),
        20: ("IQ4_NL", 32, 18), 21: ("IQ3_S", 256, 110), 22: ("IQ2_S", 256, 82), 23: ("IQ4_XS", 256, 136),
        24: ("I8", 1, 1), 25: ("I16", 1, 2), 26: ("I32", 1, 4), 27: ("I64", 1, 8), 28: ("F64", 1, 8),
        29: ("IQ1_M", 256, 56), 30: ("BF16", 1, 2), 34: ("TQ1_0", 256, 54), 35: ("TQ2_0", 256, 66), 39: ("MXFP4", 32, 17)}
SCALAR = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
CHUNK = 64 << 20
SPLIT_KEYS = ("split.no", "split.count", "split.tensors.count")
GIB = 1 << 30


class Reader:
    """Sequential reader over a file's header, refilled on demand."""

    def __init__(self, f):
        self.f, self.buf, self.base, self.pos = f, b"", 0, 0

    def need(self, n):
        while self.pos + n > self.base + len(self.buf):
            more = self.f.read(16 << 20)
            if not more: raise SystemExit("truncated GGUF header")
            self.buf = self.buf[self.pos - self.base:] + more; self.base = self.pos

    def take(self, n):
        self.need(n); s = self.pos - self.base; self.pos += n; return self.buf[s:s + n]

    def u(self, fmt):
        return struct.unpack("<" + fmt, self.take(struct.calcsize("<" + fmt)))[0]

    def string(self):
        return self.take(self.u("Q")).decode()


def skip_value(r, t):
    if t == 8: r.take(r.u("Q"))
    elif t == 9:
        et, n = r.u("I"), r.u("Q")
        if et == 8:
            for _ in range(n): r.take(r.u("Q"))
        elif et == 9: raise SystemExit("nested GGUF arrays are not supported")
        else: r.take(struct.calcsize("<" + SCALAR[et]) * n)
    else: return struct.unpack("<" + SCALAR[t], r.take(struct.calcsize("<" + SCALAR[t])))[0]


def parse(path):
    """Returns {kv: [(key, raw bytes of type+value)], values, tensors: [...], data0, align}."""
    with open(path, "rb") as f:
        r = Reader(f)
        if r.take(4) != b"GGUF": raise SystemExit(f"{path}: not a GGUF")
        if r.u("I") != 3: raise SystemExit(f"{path}: not GGUF v3")
        nt, nkv = r.u("Q"), r.u("Q")
        kv, values = [], {}
        for _ in range(nkv):
            key = r.string(); start = r.pos; t = r.u("I"); v = skip_value(r, t)
            end = r.pos; r.pos = start; raw = r.take(end - start)
            kv.append((key, raw)); values[key] = v
        align = values.get("general.alignment", 32)
        tensors = []
        for i in range(nt):
            name = r.string(); nd = r.u("I"); dims = tuple(r.u("Q") for _ in range(nd)); t = r.u("I"); off = r.u("Q")
            if t not in GGML: raise SystemExit(f"{name}: unknown ggml type {t}")
            tn, be, bb = GGML[t]; n = 1
            for d in dims: n *= d
            if dims[0] % be: raise SystemExit(f"{name}: rows are not whole {tn} blocks")
            tensors.append({"index": i, "name": name, "dims": dims, "type": t, "type_name": tn, "offset": off, "bytes": n // be * bb})
        data0 = (r.pos + align - 1) // align * align
    size = os.path.getsize(path)
    for t in tensors:
        if t["offset"] % align or data0 + t["offset"] + t["bytes"] > size: raise SystemExit(f"{path}: bad offset for {t['name']}")
    by_off = sorted(tensors, key=lambda t: t["offset"])
    for a, b in zip(by_off, by_off[1:]):
        if a["offset"] + a["bytes"] > b["offset"]: raise SystemExit(f"{path}: {a['name']} overlaps {b['name']}")
    return {"kv": kv, "values": values, "tensors": tensors, "data0": data0, "align": align, "size": size}


def pad(n, a):
    return (n + a - 1) // a * a


def kv_raw(key, t, value):
    k = key.encode()
    return struct.pack("<Q", len(k)) + k, struct.pack("<I", t) + struct.pack("<" + SCALAR[t], value)


def build_parts(src, name, max_part, last):
    """Groups the tensors into parts and returns [(part file name, header bytes, [tensors with out offset])]."""
    a = src["align"]
    if a != 32: raise SystemExit("later parts carry no general.alignment, so the source must use the default 32")
    order = [t for t in src["tensors"] if t["name"] not in last] + [t for n in last for t in src["tensors"] if t["name"] == n]
    if len(order) != len(src["tensors"]): raise SystemExit("--last names a tensor the source lacks")
    meta = [(k, raw) for k, raw in src["kv"] if k not in SPLIT_KEYS]

    def header(part_no, count, tensors, first):
        keys = [kv_raw("split.no", 2, part_no), kv_raw("split.count", 2, count), kv_raw("split.tensors.count", 5, len(order))]
        if first: keys += [(struct.pack("<Q", len(k.encode())) + k.encode(), raw) for k, raw in meta]
        out = bytearray(b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(keys)))
        for kb, vb in keys: out += kb + vb
        off = 0
        for t in tensors:
            nb = t["name"].encode()
            out += struct.pack("<Q", len(nb)) + nb + struct.pack("<I", len(t["dims"])) + struct.pack("<" + "Q" * len(t["dims"]), *t["dims"])
            out += struct.pack("<IQ", t["type"], off); off = pad(off + t["bytes"], a)
        return bytes(out) + b"\0" * (pad(len(out), a) - len(out)), off

    # Greedy grouping; header sizes depend on the tensor list, so recompute until stable (count digits are fixed).
    groups, cur = [], []
    for t in order:
        trial = cur + [t]
        h, d = header(0, 1, trial, not groups)
        if cur and len(h) + d > max_part: groups.append(cur); cur = [t]
        else: cur = trial
    groups.append(cur)
    n = len(groups); parts = []
    for i, g in enumerate(groups):
        h, d = header(i, n, g, i == 0)
        off, placed = 0, []
        for t in g: placed.append(dict(t, out_offset=off)); off = pad(off + t["bytes"], a)
        parts.append({"file": f"{name}-{i + 1:05d}-of-{n:05d}.gguf", "header": h, "tensors": placed, "bytes": len(h) + d})
    return parts


def hash_span(f, off, n, sink=None):
    h = hashlib.sha256(); f.seek(off); left = n
    while left:
        b = f.read(min(CHUNK, left))
        if not b: raise SystemExit("short read")
        h.update(b); left -= len(b)
        if sink: sink(b)
    return h.hexdigest()


def nocache(f):
    try:
        import fcntl
        fcntl.fcntl(f.fileno(), 48, 1)  # F_NOCACHE (macOS): do not crowd the served model out of the page cache
    except Exception: pass
    return f


def cmd_inspect(a):
    s = parse(a.src)
    used = sum(t["bytes"] for t in s["tensors"])
    print(json.dumps({"tensors": len(s["tensors"]), "kv": len(s["kv"]), "header_bytes": s["data0"], "file_bytes": s["size"],
                      "payload_bytes": used, "unused_bytes": s["size"] - s["data0"] - used, "alignment": s["align"],
                      "split_keys": {k: s["values"].get(k) for k in SPLIT_KEYS if k in s["values"]}}, indent=1))
    by_off = sorted(s["tensors"], key=lambda t: t["offset"])
    big = sorted(s["tensors"], key=lambda t: -t["bytes"])[:5]
    print("largest:", [(t["name"], t["type_name"], round(t["bytes"] / GIB, 2)) for t in big])
    print("header order first/last:", s["tensors"][0]["name"], "...", s["tensors"][-1]["name"])
    print("data order first/last:", by_off[0]["name"], "...", by_off[-1]["name"])
    pos = [t["index"] for t in s["tensors"] if t["name"] == "per_layer_token_embd.weight"]
    print("per_layer_token_embd header index:", pos, "of", len(s["tensors"]))
    types = {}
    for t in s["tensors"]: types[t["type_name"]] = types.get(t["type_name"], 0) + t["bytes"]
    print("bytes by type (GiB):", {k: round(v / GIB, 2) for k, v in sorted(types.items())})


def cmd_plan(a, quiet=False):
    s = parse(a.src); parts = build_parts(s, a.name, int(a.max_part_gib * GIB), a.last)
    if not quiet:
        for p in parts:
            print(f"{p['file']}  {p['bytes'] / GIB:7.2f} GiB  {p['bytes'] / 1e9:7.2f} GB  {len(p['tensors']):4d} tensors  "
                  f"{p['tensors'][0]['name']} .. {p['tensors'][-1]['name']}")
        print(f"total {sum(p['bytes'] for p in parts) / 1e9:.2f} GB in {len(parts)} parts")
    return s, parts


def cmd_write(a):
    s, parts = cmd_plan(a)
    os.makedirs(a.out_dir, exist_ok=True)
    for p in parts:
        if os.path.exists(os.path.join(a.out_dir, p["file"])): raise SystemExit(f"{p['file']} exists; refusing to overwrite")
    t0, record = time.time(), {"source": a.src, "source_bytes": s["size"], "name": a.name, "parts": []}
    with nocache(open(a.src, "rb")) as fi:
        for p in parts:
            path = os.path.join(a.out_dir, p["file"]); tmp = path + ".partial"
            with nocache(open(tmp, "wb")) as fo:
                fo.write(p["header"]); entries = []
                for t in p["tensors"]:
                    assert fo.tell() == len(p["header"]) + t["out_offset"]
                    digest = hash_span(fi, s["data0"] + t["offset"], t["bytes"], fo.write)
                    fo.write(b"\0" * (pad(t["bytes"], s["align"]) - t["bytes"]))
                    entries.append({"name": t["name"], "type": t["type_name"], "dims": t["dims"], "bytes": t["bytes"], "sha256": digest})
                fo.flush(); os.fsync(fo.fileno())
                assert fo.tell() == p["bytes"], (fo.tell(), p["bytes"])
            os.rename(tmp, path)
            record["parts"].append({"file": p["file"], "bytes": p["bytes"], "tensors": entries})
            print(f"wrote {p['file']} {p['bytes'] / 1e9:.2f} GB  ({time.time() - t0:.0f}s)", flush=True)
    record["seconds"] = round(time.time() - t0, 1)
    json.dump(record, open(os.path.join(a.out_dir, "repack.json"), "w"), indent=1)


def cmd_verify(a):
    src = parse(a.src)
    files = sorted(f for f in os.listdir(a.out_dir) if f.endswith(".gguf") and re.match(r".*-\d{5}-of-\d{5}\.gguf$", f))
    if not files: raise SystemExit("no split parts found")
    seen, bad, report = {}, [], {"parts": []}
    first = None
    for i, fn in enumerate(files):
        path = os.path.join(a.out_dir, fn); p = parse(path)
        v = p["values"]
        if v.get("split.no") != i or v.get("split.count") != len(files) or v.get("split.tensors.count") != len(src["tensors"]):
            bad.append(f"{fn}: split keys {[v.get(k) for k in SPLIT_KEYS]}")
        if i == 0:
            first = p
            want = [(k, raw) for k, raw in src["kv"] if k not in SPLIT_KEYS]
            got = [(k, raw) for k, raw in p["kv"] if k not in SPLIT_KEYS]
            if want != got: bad.append("first part metadata differs from the source")
        elif set(k for k, _ in p["kv"]) != set(SPLIT_KEYS): bad.append(f"{fn}: carries keys beyond split.*")
        # Payloads must be contiguous, aligned and fill the file exactly.
        cur = 0
        for t in sorted(p["tensors"], key=lambda t: t["offset"]):
            if t["offset"] != cur: bad.append(f"{fn}: gap before {t['name']}")
            cur = pad(t["offset"] + t["bytes"], p["align"])
        if p["data0"] + cur != p["size"]: bad.append(f"{fn}: size {p['size']} != header + payloads {p['data0'] + cur}")
        # One sequential pass: whole-file SHA-256 and each tensor's payload SHA-256.
        fh, spans = hashlib.sha256(), {t["name"]: t for t in p["tensors"]}
        starts = sorted(((p["data0"] + t["offset"], t["name"]) for t in p["tensors"]))
        th = {}
        with nocache(open(path, "rb")) as f:
            fh.update(f.read(p["data0"])); pos = p["data0"]; k = 0; active = []
            while True:
                b = f.read(CHUNK)
                if not b: break
                end = pos + len(b); fh.update(b)
                while k < len(starts) and starts[k][0] < end:
                    active.append(starts[k][1]); th[starts[k][1]] = hashlib.sha256(); k += 1
                still = []
                for nm in active:
                    t = spans[nm]; ts = p["data0"] + t["offset"]; te = ts + t["bytes"]
                    lo, hi = max(ts, pos), min(te, end)
                    if lo < hi: th[nm].update(b[lo - pos:hi - pos])
                    if te > end: still.append(nm)
                active = still; pos = end
        for t in p["tensors"]:
            if t["name"] in seen: bad.append(f"{t['name']} in two parts")
            seen[t["name"]] = dict(t, part=fn, sha256=th[t["name"]].hexdigest())
        report["parts"].append({"file": fn, "bytes": p["size"], "sha256": fh.hexdigest(), "tensors": len(p["tensors"])})
        print(f"{fn}  {p['size']} bytes  sha256 {fh.hexdigest()}", flush=True)
    # Compare with the source, hashing its payloads again.
    with nocache(open(a.src, "rb")) as fi:
        for t in src["tensors"]:
            o = seen.get(t["name"])
            if not o: bad.append(f"{t['name']} missing"); continue
            if (o["type"], o["dims"], o["bytes"]) != (t["type"], t["dims"], t["bytes"]): bad.append(f"{t['name']}: type/dims differ")
            elif hash_span(fi, src["data0"] + t["offset"], t["bytes"]) != o["sha256"]: bad.append(f"{t['name']}: payload differs")
    if len(seen) != len(src["tensors"]): bad.append(f"{len(seen)} tensors in parts, {len(src['tensors'])} in source")
    report.update(tensors=len(seen), failures=bad)
    json.dump(report, open(os.path.join(a.out_dir, "verify.json"), "w"), indent=1)
    print(json.dumps({"tensors": len(seen), "parts": len(files), "failures": bad[:20], "n_failures": len(bad)}, indent=1))
    sys.exit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for c in ("inspect", "plan", "write", "verify"):
        p = sp.add_parser(c); p.add_argument("src")
        if c in ("write", "verify"): p.add_argument("out_dir")
        if c in ("plan", "write"):
            p.add_argument("name"); p.add_argument("--max-part-gib", type=float, default=45.0)
            p.add_argument("--last", action="append", default=None)
    a = ap.parse_args()
    if getattr(a, "last", "x") is None: a.last = ["per_layer_token_embd.weight"]
    {"inspect": cmd_inspect, "plan": cmd_plan, "write": cmd_write, "verify": cmd_verify}[a.cmd](a)


if __name__ == "__main__":
    main()
