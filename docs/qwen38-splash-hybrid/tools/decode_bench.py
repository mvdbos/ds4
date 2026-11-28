"""Longer, repeated decode benchmark against a running Splash server (QWEN38_SPLASH_HYBRID_PLAN.md, speed).

Two depths, each a fixed prompt sized exactly with count_tokens: ~4K tokens (start of ds4.c) and ~128K
tokens (metal/*.metal then ds4_metal.m). Each depth asks for a long rewrite, 1,024 output tokens, five
times. The first call prefills; the next four decode on the cached prefix. Decode rate and DFlash2
acceptance come from Splash's `timings` (predicted_per_second excludes the first emission).

Usage: python3 -I decode_bench.py --repo REPO --model MODEL --out OUT.json [--reps 5]
"""
import argparse, glob, http.client, json, statistics, time

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True); ap.add_argument("--model", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--reps", type=int, default=5); ap.add_argument("--port", type=int, default=8000)
args = ap.parse_args()


def post(path, body, timeout=3600):
    c = http.client.HTTPConnection("127.0.0.1", args.port, timeout=timeout)
    c.request("POST", path, json.dumps(body), {"content-type": "application/json"})
    r = c.getresponse(); d = json.loads(r.read()); c.close(); return r.status, d


def text(files): return "".join(open(p, encoding="utf-8", errors="replace").read() for p in files)


Q = "Rewrite the code above in Rust, completely, file by file, without omitting anything."
depths = {"4K": (text([f"{args.repo}/ds4.c"]), 4096),
          "128K": (text(sorted(glob.glob(f"{args.repo}/metal/*.metal")) + [f"{args.repo}/ds4_metal.m"]), 131072)}


def msgs(body): return [{"role": "user", "content": body + "\n\n" + Q}]


def count(m):
    return post("/v1/chat/completions/count_tokens", {"model": args.model, "messages": m, "reasoning_effort": "low"})[1]["input_tokens"]


results = {}
for name, (corpus, target) in depths.items():
    lo, hi = 0, len(corpus)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if count(msgs(corpus[:mid])) <= target: lo = mid
        else: hi = mid - 1
    m = msgs(corpus[:lo]); runs = []
    for rep in range(args.reps):
        t0 = time.time()
        st, r = post("/v1/chat/completions", {"model": args.model, "messages": m, "max_tokens": 1024, "reasoning_effort": "low",
                                               "temperature": 0.0, "seed": 1234 + rep})
        t = r.get("timings") or {}
        runs.append({"rep": rep, "status": st, "wall_s": time.time() - t0, "prompt_n": t.get("prompt_n"), "cache_n": t.get("cache_n"),
                     "predicted_n": t.get("predicted_n"), "tg_per_s": t.get("predicted_per_second"), "pp_per_s": t.get("prompt_per_second"),
                     "draft_n": t.get("draft_n"), "draft_accepted": t.get("draft_n_accepted"),
                     "finish": ((r.get("choices") or [{}])[0]).get("finish_reason")})
        print(name, json.dumps(runs[-1]), flush=True)
    warm = [x for x in runs[1:] if x["tg_per_s"]]
    results[name] = {"prompt_tokens": count(m), "runs": runs,
                     "tg_mean_warm": statistics.mean(x["tg_per_s"] for x in warm) if warm else None,
                     "tg_stdev_warm": statistics.stdev(x["tg_per_s"] for x in warm) if len(warm) > 1 else None,
                     "acceptance_warm": (sum(x["draft_accepted"] or 0 for x in warm) / max(1, sum(x["draft_n"] or 0 for x in warm))) if warm else None,
                     "tokens_per_cycle_note": "1 + accepted/cycles is in Splash's Done log line"}
json.dump({"model": args.model, "results": results}, open(args.out, "w"), indent=1)
print(json.dumps({k: {kk: v[kk] for kk in ("prompt_tokens", "tg_mean_warm", "tg_stdev_warm", "acceptance_warm")} for k, v in results.items()}, indent=1))
