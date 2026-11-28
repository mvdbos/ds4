"""Dump Splash production-runtime logits for every reference case (QWEN38_SPLASH_HYBRID_PLAN.md, E1).

Runs Splash 1.7.3's teacher-logits once per case: a window END = n - 1 (the tool needs the true next id
at the end) with ROWS the largest multiple of the verify rows (8) below END. Output: ROWS + 1 rows of
fp32 logits for positions END - ROWS - 1 .. END - 1, in OUT/<case>-<END>.f32.

Cases: the 21 of jyohukuchan/qwen38-flash-next-bf16-logits (corpus/all-cases.json) and the 3 Splash
reference passages (nitinpanj, <name>.passage.json), prefixed "splash_".

Usage: python3 -I kld_dump.py TEACHER_LOGITS_DIR MODEL_ROOT REF_ROOT OUT_DIR
TEACHER_LOGITS_DIR is a Splash checkout with build/engine-tests/teacher-logits and build/splash.metallib.
"""
import json, os, struct, subprocess, sys, time

TL, ROOT, REF, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
TOK = os.path.join(OUT, "tokens"); os.makedirs(TOK, exist_ok=True)
KROWS = 8


def window(ids, krows=8):
    """END and ROWS for a case: teacher forcing needs ordinary ids (Splash ends a forced cycle at a special
    token such as <|im_end|> or <think>), so the window lies in the longest run of ids < 248044; ROWS is a
    multiple of the verify rows below END. A case without special ids keeps END = n - 1."""
    best, start = (0, -1), None
    for i, t in enumerate(list(ids) + [248044]):
        if t < 248044 and start is None: start = i
        elif t >= 248044 and start is not None:
            if i - 1 - start > best[1] - best[0]: best = (start, i - 1)
            start = None
    a, b = best
    end = min(b, len(ids) - 1)
    return end, min((end - a) // krows * krows, (end - 1) // krows * krows)
cases = [(c["id"], c["token_ids"]) for c in json.load(open(os.path.join(REF, "ref-jyohukuchan/corpus/all-cases.json")))["cases"]]
for name in ("short", "code", "long4k"):
    d = json.load(open(os.path.join(REF, "ref-splash-nitinpanj", name + ".passage.json")))[name]
    cases.append(("splash_" + name, d["ids"]))
log = []
for cid, ids in cases:
    end, rows = window(ids, KROWS)
    tok = os.path.join(TOK, cid + ".u32")
    open(tok, "wb").write(struct.pack(f"<{len(ids)}I", *ids))
    out = os.path.join(OUT, cid)
    if os.path.exists(f"{out}-{end}.f32") and os.path.getsize(f"{out}-{end}.f32") == (rows + 1) * 248320 * 4:
        log.append({"case": cid, "skipped": "exists"}); continue
    t0 = time.time()
    p = subprocess.run([os.path.join(TL, "build/engine-tests/teacher-logits"), os.path.join(TL, "build/splash.metallib"), ROOT, tok, out,
                        "--window", f"{end}:{rows}", "--kv-format", "bf16", "--state-format", "fp32", "--ple-memory", "733M"],
                       cwd=TL, capture_output=True, text=True)
    line = [l for l in p.stdout.splitlines() + p.stderr.splitlines() if l.startswith("window ")]
    entry = {"case": cid, "n": len(ids), "end": end, "rows": rows, "rc": p.returncode, "seconds": round(time.time() - t0, 1),
             "summary": line[-1] if line else (p.stderr.strip().splitlines() or ["?"])[-1]}
    log.append(entry); print(json.dumps(entry), flush=True)
json.dump({"model_root": ROOT, "cases": log}, open(os.path.join(OUT, "dump_log.json"), "w"), indent=1)
