"""Verify the hybrid plan's downloads against their published SHA-256 values.

- donor: the donor repo's sha256sums.txt (Q5-PLE8 lines for the files present)
- jyohukuchan: manifest.json `files` (entries whose file was downloaded)
- nitinpanj: Hugging Face LFS oids (sha256) from the API tree at the pinned revision

Usage: python3 -I verify_downloads.py ROOT OUT_JSON
"""
import hashlib, json, os, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT, OUT = sys.argv[1], sys.argv[2]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(16 << 20): h.update(chunk)
    return h.hexdigest()


jobs = []  # (set, relpath, abspath, expected, bytes)
d = os.path.join(ROOT, "donor-Q5-PLE8")
for line in open(os.path.join(d, "sha256sums.txt")):
    exp, rel = line.split()
    p = os.path.join(d, rel)
    if os.path.exists(p): jobs.append(("donor", rel, p, exp, None))
j = os.path.join(ROOT, "ref-jyohukuchan")
for e in json.load(open(os.path.join(j, "manifest.json")))["files"]:
    p = os.path.join(j, e["path"])
    if os.path.exists(p): jobs.append(("jyohukuchan", e["path"], p, e["sha256"], e["bytes"]))
n = os.path.join(ROOT, "ref-splash-nitinpanj"); rev = open(os.path.join(n, "REVISION")).read().strip()
tree = json.load(urllib.request.urlopen(f"https://huggingface.co/api/models/nitinpanj/Qwen3.8-Flash-Next-reference-logits/tree/{rev}", timeout=60))
for e in tree:
    if e["type"] == "file" and e.get("lfs"):
        p = os.path.join(n, e["path"])
        if os.path.exists(p): jobs.append(("nitinpanj", e["path"], p, e["lfs"]["oid"], e["size"]))


def check(job):
    s, rel, p, exp, nbytes = job
    got = sha(p); size = os.path.getsize(p)
    return {"set": s, "file": rel, "ok": got == exp and (nbytes is None or nbytes == size), "sha256": got, "expected": exp, "bytes": size}


with ThreadPoolExecutor(3) as ex: res = list(ex.map(check, jobs))
missing_donor = [l.split()[1] for l in open(os.path.join(d, "sha256sums.txt")) if "Q5-PLE8/" in l and "-0000" in l and "table" not in l
                 and not os.path.exists(os.path.join(d, l.split()[1]))]
summary = {"checked": len(res), "failed": [r for r in res if not r["ok"]], "missing_donor_body": missing_donor, "files": res}
json.dump(summary, open(OUT, "w"), indent=1)
print(json.dumps({"checked": len(res), "failed": len(summary["failed"]), "missing_donor_body": missing_donor,
                  "by_set": {s: sum(1 for r in res if r["set"] == s and r["ok"]) for s in ("donor", "jyohukuchan", "nitinpanj")}}))
