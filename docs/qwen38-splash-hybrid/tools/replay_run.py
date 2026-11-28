"""Replay the agent cut points against a running Splash server (QWEN38_SPLASH_HYBRID_PLAN.md, E2 agent replay).

Per cut: Splash's count_tokens of the rebuilt request (with tools) against the prompt size pi recorded,
which checks the rebuild's fidelity; then the request itself (temperature 0, seed 1234, reasoning effort
medium as pi used, max 8,192 tokens). Records the tool calls, whether each parses as JSON and carries
its schema's required keys, and timings. Outputs go to OUT_DIR (local); the summary to SUMMARY holds
tool names, flags and hashes only.

`compare` mode sets two runs and the originals side by side: same tool, identical arguments,
same argument keys.

Usage: replay_run.py run REQ_DIR CUTS_JSON MODEL OUT_DIR SUMMARY_JSON
       replay_run.py compare REQ_DIR CUTS_JSON RUN_A_DIR RUN_B_DIR OUT_JSON
"""
import hashlib, http.client, json, os, sys, time


def post(path, body, timeout=3600):
    c = http.client.HTTPConnection("127.0.0.1", 8000, timeout=timeout)
    c.request("POST", path, json.dumps(body), {"content-type": "application/json"})
    r = c.getresponse(); d = json.loads(r.read()); c.close(); return r.status, d


def calls_of(resp):
    msg = ((resp.get("choices") or [{}])[0]).get("message") or {}
    out = []
    for tc in msg.get("tool_calls") or []:
        f = tc.get("function") or {}; raw = f.get("arguments")
        try: args = json.loads(raw) if isinstance(raw, str) else raw; ok = isinstance(args, dict)
        except Exception: args, ok = None, False
        out.append({"name": f.get("name"), "arguments": args, "json_ok": ok})
    return out, msg.get("content")


def required_ok(call, tools):
    t = next((x for x in tools if x["function"]["name"] == call["name"]), None)
    if t is None or not call["json_ok"]: return False
    req = (t["function"].get("parameters") or {}).get("required") or []
    return all(k in call["arguments"] for k in req)


def h(o): return hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()


mode = sys.argv[1]
if mode == "run":
    REQ, CUTS, MODEL, OUT, SUM = sys.argv[2:7]
    os.makedirs(OUT, exist_ok=True)
    cuts = json.load(open(CUTS))["cuts"]; res = []
    for c in cuts:
        req = json.load(open(os.path.join(REQ, c["id"] + ".request.json")))
        body = {"model": MODEL, "messages": req["messages"], "tools": req["tools"]}
        st, ct = post("/v1/chat/completions/count_tokens", dict(body, reasoning_effort="medium"))
        n = ct.get("input_tokens") if st == 200 else None
        t0 = time.time()
        st, r = post("/v1/chat/completions", dict(body, reasoning_effort="medium", temperature=0.0, seed=1234, max_tokens=8192))
        wall = time.time() - t0
        json.dump(r, open(os.path.join(OUT, c["id"] + ".response.json"), "w"))
        calls, content = calls_of(r) if st == 200 else ([], None)
        t = r.get("timings") or {}
        entry = {"id": c["id"], "status": st, "count_tokens": n, "original_prompt_tokens": c["original_prompt_tokens"],
                 "fidelity_ratio": (n / c["original_prompt_tokens"]) if n else None, "wall_s": round(wall, 1),
                 "prompt_n": t.get("prompt_n"), "cache_n": t.get("cache_n"), "predicted_n": t.get("predicted_n"),
                 "finish": ((r.get("choices") or [{}])[0]).get("finish_reason"), "tools_called": [x["name"] for x in calls],
                 "json_ok": all(x["json_ok"] for x in calls) if calls else None, "required_ok": all(required_ok(x, req["tools"]) for x in calls) if calls else None,
                 "args_sha256": h([x["arguments"] for x in calls]), "text_only": bool(content) and not calls, "error": r.get("error")}
        res.append(entry); print(json.dumps(entry), flush=True)
    json.dump({"model": MODEL, "results": res}, open(SUM, "w"), indent=1)
elif mode == "compare":
    REQ, CUTS, A, B, OUTJ = sys.argv[2:7]
    cuts = json.load(open(CUTS))["cuts"]; rows = []
    for c in cuts:
        orig = json.load(open(os.path.join(REQ, c["id"] + ".original.json")))
        ra, _ = calls_of(json.load(open(os.path.join(A, c["id"] + ".response.json"))))
        rb, _ = calls_of(json.load(open(os.path.join(B, c["id"] + ".response.json"))))
        def first(x): return x[0] if x else {"name": None, "arguments": None}
        o, a, b = first(orig), first(ra), first(rb)
        def keys(x): return sorted((x.get("arguments") or {}).keys()) if isinstance(x.get("arguments"), dict) else None
        rows.append({"id": c["id"], "depth": c["original_prompt_tokens"], "original_tool": o["name"], "A_tool": a["name"], "B_tool": b["name"],
                     "A_same_tool_as_original": a["name"] == o["name"], "B_same_tool_as_original": b["name"] == o["name"],
                     "A_B_same_tool": a["name"] == b["name"], "A_B_identical_args": a.get("arguments") == b.get("arguments"),
                     "A_B_same_arg_keys": keys(a) == keys(b), "A_identical_to_original": a.get("arguments") == o.get("arguments"),
                     "B_identical_to_original": b.get("arguments") == o.get("arguments")})
    tot = lambda k: sum(1 for r in rows if r[k])
    summary = {k: tot(k) for k in ("A_same_tool_as_original", "B_same_tool_as_original", "A_B_same_tool", "A_B_identical_args",
                                   "A_B_same_arg_keys", "A_identical_to_original", "B_identical_to_original")}
    json.dump({"A": A, "B": B, "cuts": len(rows), "summary": summary, "rows": rows}, open(OUTJ, "w"), indent=1)
    print(json.dumps({"cuts": len(rows), "summary": summary}, indent=1))
