"""E0 memory/speed measurement against a running Splash server (QWEN38_SPLASH_HYBRID_PLAN.md, Evaluation E0).

Samples /status plus macOS pressure level and swap every second (raw snapshots gzip-archived), sizes
prompts exactly with /v1/chat/completions/count_tokens, and runs a fixed request sequence:

  R1 cold full window: 262,143 prompt tokens + 1 output token          (corpus: ds4.c)
  R2 long output to the full window: ~254K prompt + rest of the window  (corpus: speed-bench/promessi_sposi.txt)
  R3-R5 distinct ~200K prompts, 256 output tokens (prefix-cache growth) (metal/*.metal, ds4_metal.m, tests/*.c)
  R6 warm follow-up on R3's corpus, 256 output tokens

Corpora come from the repository checkout given by --repo, so a candidate run with the same commit sends
byte-identical prompts. Aborts the sequence on critical memory pressure or swap growth past --max-swap-gib.

Usage: python3 -I e0_measure.py --repo REPO --raw-dir DIR --summary OUT.json [--label baseline-110G]
"""
import argparse, glob, gzip, hashlib, http.client, json, os, subprocess, sys, threading, time

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True)
ap.add_argument("--raw-dir", required=True)
ap.add_argument("--summary", required=True)
ap.add_argument("--label", default="baseline")
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--port", type=int, default=8000)
ap.add_argument("--model", default="local/Qwen3.8-Flash-Next-Q4-Splash")
ap.add_argument("--max-swap-gib", type=float, default=4.0)
ap.add_argument("--only", default="R1,R2,R3,R4,R5,R6")
args = ap.parse_args()
os.makedirs(args.raw_dir, exist_ok=True)
WINDOW = 262144
stop = threading.Event()
abort_reason = []
events = []


def ev(kind, **kw):
    e = {"t": time.time(), "event": kind, **kw}; events.append(e); print(json.dumps(e), flush=True)


def http_json(method, path, body=None, timeout=60):
    c = http.client.HTTPConnection(args.host, args.port, timeout=timeout)
    c.request(method, path, body=json.dumps(body) if body is not None else None,
              headers={"content-type": "application/json"} if body is not None else {})
    r = c.getresponse(); data = r.read(); c.close()
    return r.status, json.loads(data) if data else None


def sysctl(name):
    try: return subprocess.run(["sysctl", "-n", name], capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception: return None


def swap_used_gib():
    s = sysctl("vm.swapusage") or ""
    try: return float(s.split("used = ")[1].split("M")[0]) / 1024
    except Exception: return None


samples = []


def sampler():
    swap0 = swap_used_gib()
    with gzip.open(os.path.join(args.raw_dir, "status.jsonl.gz"), "at") as raw:
        while not stop.is_set():
            t = time.time()
            try: st, s = http_json("GET", "/status", timeout=10)
            except Exception as e: st, s = None, {"error": str(e)}
            lvl, swap = sysctl("kern.memorystatus_vm_pressure_level"), swap_used_gib()
            raw.write(json.dumps({"t": t, "pressure_level": lvl, "swap_used_gib": swap, "status": s}) + "\n")
            if isinstance(s, dict) and "memory_governor" in s:
                g = s["memory_governor"]; acc = {a["name"]: a["current_bytes"] for a in g.get("accounts", [])}
                samples.append({"t": t, "charged": g["charged_bytes"], "headroom": g["headroom_bytes"],
                                "host_available": g["host_available_bytes"], "host_headroom": g["host_headroom_bytes"],
                                "growth_allowed": g["growth_allowed"], "denied": g["denied_reservations"],
                                "pressure": s.get("memory_pressure"), "kv": acc.get("kv"), "states": acc.get("states"),
                                "fixed": acc.get("fixed"), "hot_kv": acc.get("hot_kv"), "kv_staging": acc.get("kv_staging"),
                                "spilled_pages": s.get("kv_spill", {}).get("pages", {}).get("spilled"),
                                "kv_cache_pages": s.get("kv", {}).get("pages_cache"), "pressure_level": lvl, "swap_gib": swap})
            if lvl == "4": abort_reason.append("critical memory pressure")
            if swap is not None and swap0 is not None and swap - swap0 > args.max_swap_gib:
                abort_reason.append(f"swap grew {swap - swap0:.2f} GiB")
            stop.wait(max(0.0, 1.0 - (time.time() - t)))


def corpus(name):
    R = args.repo
    files = {"ds4c": [f"{R}/ds4.c"], "promessi": [f"{R}/speed-bench/promessi_sposi.txt"],
             "metal": sorted(glob.glob(f"{R}/metal/*.metal")), "metalm": [f"{R}/ds4_metal.m"],
             "tests": sorted(glob.glob(f"{R}/tests/*.c"))}[name]
    text = "".join(open(p, encoding="utf-8", errors="replace").read() for p in files)
    return text, files


def messages(text, question):
    return [{"role": "user", "content": text + "\n\n" + question}]


EFFORT = ["low"]  # count with the effort the request sends: the reasoning template adds tokens


def count(msgs):
    st, r = http_json("POST", "/v1/chat/completions/count_tokens",
                      {"model": args.model, "messages": msgs, "reasoning_effort": EFFORT[0]}, timeout=120)
    assert st == 200, r; return r["input_tokens"]


def fit(text, question, target):
    lo, hi = 0, len(text)
    while lo < hi:  # largest prefix whose prompt is <= target tokens
        mid = (lo + hi + 1) // 2
        if count(messages(text[:mid], question)) <= target: lo = mid
        else: hi = mid - 1
    body = text[:lo]; n = count(messages(body, question))
    pad = 0
    while n < target and pad < 64:  # top up with one-token words to hit the target exactly
        body += " a"; pad += 1; n = count(messages(body, question))
    if n > target: body = body[:-2]; n = count(messages(body, question))
    return body, n


def run(rid, text, question, prompt_target, max_tokens, effort):
    EFFORT[0] = effort
    body, n = fit(text, question, prompt_target)
    msgs = messages(body, question)
    h = hashlib.sha256(json.dumps(msgs).encode()).hexdigest()
    ev("request_start", id=rid, prompt_tokens=n, max_tokens=max_tokens, messages_sha256=h)
    req = {"model": args.model, "messages": msgs, "max_tokens": max_tokens, "reasoning_effort": effort, "temperature": 0.0, "seed": 1234}

    def disk():
        try:
            d = http_json("GET", "/status", timeout=10)[1].get("disk", {})
            return {k: d.get(k) for k in ("read_bytes", "spilled_kv_read_bytes", "written_bytes", "kv_restores", "kv_demotions", "kv_blocks", "used_bytes")}
        except Exception: return {}
    d0 = disk()
    t0 = time.time()
    try: st, r = http_json("POST", "/v1/chat/completions", req, timeout=3600)
    except Exception as e: st, r = None, {"error": str(e)}
    t1 = time.time()
    d1 = disk()
    out = {"id": rid, "prompt_tokens": n, "max_tokens": max_tokens, "status": st, "wall_s": t1 - t0, "t0": t0, "t1": t1,
           "messages_sha256": h, "usage": (r or {}).get("usage"), "timings": (r or {}).get("timings"),
           "finish_reason": ((r or {}).get("choices") or [{}])[0].get("finish_reason"), "error": (r or {}).get("error"),
           "disk_delta": {k: (d1.get(k) or 0) - (d0.get(k) or 0) for k in d1 if isinstance(d1.get(k), (int, float))}}
    ev("request_end", **{k: v for k, v in out.items() if k not in ("t0", "t1")})
    return out


th = threading.Thread(target=sampler, daemon=True); th.start()
ev("start", label=args.label)
time.sleep(20)
plan = {
    "R1": ("ds4c", "Name the programming language of the code above in one word.", WINDOW - 1, 1, "low"),
    "R2": ("promessi", "Translate the last chapter of the text above into English, completely and faithfully, without summarizing.", 254000, None, "low"),
    # R2 stopped after 860 tokens on 2026-11-28; R2b is a task whose answer outruns the window.
    "R2b": ("promessi", "Write the numbers from 1 to 4000, one per line, each followed by its Italian name in words. Do not stop early.", 254000, None, "low"),
    "R3": ("metal", "Describe in three sentences what the code above does.", 200000, 256, "low"),
    "R4": ("metalm", "Describe in three sentences what the code above does.", 200000, 256, "low"),
    "R5": ("tests", "Describe in three sentences what the code above does.", 200000, 256, "low"),
    "R6": ("metal", "List the three most important kernels in the code above and say why.", 200000, 256, "low"),
    # Session switch: return to R2/R2b's corpus after R3-R6 pushed it out of memory; its prefix should come
    # back from the SSD cache (watch cache_n, disk read bytes and kv_restores) instead of a cold prefill.
    "R7": ("promessi", "Who is the main antagonist in the text above? Answer in two sentences.", 254000, 256, "low"),
}
results, sources = [], {}
for rid in args.only.split(","):
    if abort_reason: ev("abort", reason=abort_reason[0]); break
    name, q, target, mx, effort = plan[rid]
    text, files = corpus(name); sources[rid] = [os.path.relpath(p, args.repo) for p in files]
    if mx is None: mx = WINDOW - target
    results.append(run(rid, text, q, target, mx, effort))
    time.sleep(20)
time.sleep(40)
stop.set(); th.join(timeout=15)
ev("end")


def ext(key, fn):
    vals = [s[key] for s in samples if s.get(key) is not None]
    return fn(vals) if vals else None


G = 2**30
summary = {"label": args.label, "samples": len(samples), "abort": abort_reason[:1], "requests": results, "sources": sources,
           "repo_head": subprocess.run(["git", "-C", args.repo, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
           "peak_charged_gib": ext("charged", max) / G if samples else None,
           "min_host_headroom_gib": ext("host_headroom", min) / G if samples else None,
           "min_host_available_gib": ext("host_available", min) / G if samples else None,
           "peak_kv_gib": ext("kv", max) / G if samples else None,
           "max_denied_reservations": ext("denied", max), "growth_refused_samples": sum(1 for s in samples if s["growth_allowed"] is False),
           "pressure_levels": sorted({s["pressure_level"] for s in samples if s["pressure_level"]}),
           "swap_gib_start_end_max": [samples[0]["swap_gib"], samples[-1]["swap_gib"], ext("swap_gib", max)] if samples else None,
           "max_spilled_pages": ext("spilled_pages", max), "events": events}
# per-request extrema of the paired samples
for r in results:
    win = [s for s in samples if r["t0"] <= s["t"] <= r["t1"]]
    if win:
        r["peak_charged_gib"] = max(s["charged"] for s in win) / G
        r["min_host_headroom_gib"] = min(s["host_headroom"] for s in win) / G
        r["min_host_available_gib"] = min(s["host_available"] for s in win) / G
json.dump(summary, open(args.summary, "w"), indent=1)
json.dump(samples, open(os.path.join(args.raw_dir, "samples_compact.json"), "w"))
print(json.dumps({k: v for k, v in summary.items() if k not in ("events", "requests")}, indent=1))
