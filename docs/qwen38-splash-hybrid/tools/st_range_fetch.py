"""Fetch whole BF16 tensors (or expert slices of fused 3D tensors) from a Hugging Face safetensors repo by
HTTP range reads, resumably (UNCENSOR_RESEARCH.md, plan). Each tensor lands as OUT/<name>.bf16 (raw
little-endian bf16, row-major in the safetensors shape) next to OUT/<name>.json (shape, source, sha256).

Usage: python3 -I st_range_fetch.py REPO REV OUT_DIR SPEC [SPEC ...] [--workers N] [--experts e1,e2,...]
SPEC is a regex over tensor names. With --experts, 3D tensors are fetched only for those leading indices
(OUT/<name>.e<k>.bf16).
"""
import sys, os, re, json, struct, hashlib, urllib.request, concurrent.futures as cf, time
args = sys.argv[1:]
W = 8; EXP = None
if "--workers" in args: i = args.index("--workers"); W = int(args[i + 1]); del args[i:i + 2]
if "--experts" in args: i = args.index("--experts"); EXP = [int(x) for x in args[i + 1].split(",")]; del args[i:i + 2]
REPO, REV, OUT = args[:3]; SPECS = [re.compile(s) for s in args[3:]]
BASE = f"https://huggingface.co/{REPO}/resolve/{REV}/"; UA = {"User-Agent": "safetensors-range-reader"}
os.makedirs(OUT, exist_ok=True); CH = 64 << 20
def get(url, a, n):
    for k in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, "Range": f"bytes={a}-{a+n-1}"}), timeout=600) as r: b = r.read()
            if len(b) == n: return b
        except Exception as e: err = e; time.sleep(2 + 3 * k)
    raise RuntimeError(f"range read failed {url} {a}+{n}: {err}")
idx = os.path.join(OUT, "index.json")
if not os.path.exists(idx): open(idx, "wb").write(urllib.request.urlopen(urllib.request.Request(BASE + "model.safetensors.index.json", headers=UA)).read())
WMAP = json.load(open(idx))["weight_map"]
HDR = {}
def header(shard):
    if shard not in HDR:
        cp = os.path.join(OUT, shard + ".hdr.json")
        if not os.path.exists(cp):
            (n,) = struct.unpack("<Q", get(BASE + shard, 0, 8)); h = json.loads(get(BASE + shard, 8, n)); h["__base__"] = 8 + n
            json.dump(h, open(cp, "w"))
        HDR[shard] = json.load(open(cp))
    return HDR[shard]
jobs = []
for name in sorted(WMAP):
    if not any(s.search(name) for s in SPECS): continue
    shard = WMAP[name]; t = header(shard)[name]; assert t["dtype"] == "BF16", (name, t["dtype"])
    a0 = header(shard)["__base__"] + t["data_offsets"][0]; nbytes = t["data_offsets"][1] - t["data_offsets"][0]
    if EXP is not None and len(t["shape"]) == 3:
        per = nbytes // t["shape"][0]
        for e in EXP: jobs.append((f"{name}.e{e}", shard, a0 + e * per, per, t["shape"][1:]))
    else: jobs.append((name, shard, a0, nbytes, t["shape"]))
total = sum(j[3] for j in jobs); done = [0]; t0 = time.time()
print(f"{len(jobs)} tensors, {total/2**30:.2f} GiB", flush=True)
def fetch(job):
    name, shard, a0, n, shape = job
    fp = os.path.join(OUT, name + ".bf16"); mp = os.path.join(OUT, name + ".json")
    if os.path.exists(mp): done[0] += n; return name, "cached"
    with open(fp + ".part", "wb") as f: f.truncate(n)
    chunks = [(o, min(CH, n - o)) for o in range(0, n, CH)]
    def one(c):
        o, m = c; b = get(BASE + shard, a0 + o, m)
        with open(fp + ".part", "r+b") as f: f.seek(o); f.write(b)
        done[0] += m
    with cf.ThreadPoolExecutor(W) as ex: list(ex.map(one, chunks))
    h = hashlib.sha256()
    with open(fp + ".part", "rb") as f:
        for b in iter(lambda: f.read(64 << 20), b""): h.update(b)
    os.replace(fp + ".part", fp)
    json.dump({"name": name, "repo": REPO, "rev": REV, "shard": shard, "offset": a0, "bytes": n, "shape": shape, "sha256": h.hexdigest()}, open(mp, "w"))
    el = time.time() - t0
    return name, f"{done[0]/2**30:.2f}/{total/2**30:.2f} GiB, {done[0]/max(el,1e-9)/1e6:.0f} MB/s"
for job in jobs:
    print(*fetch(job), flush=True)
print("DONE", f"{time.time()-t0:.0f}s", flush=True)
