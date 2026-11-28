"""Build real-agent replay requests from pi transcripts (QWEN38_SPLASH_HYBRID_PLAN.md, E2 agent replay).

Each cut point sits just before an assistant turn that made a tool call, before the session's first
compaction, in a death-rally session, with a text-only history (no screenshot parts). The request
rebuilds what the model saw: the system prompt, the 28 tool definitions (pi's `toolsAdded`), the user
turn, pi's injected custom messages (as user turns), and every prior assistant turn (text plus tool calls;
past thinking dropped, as the chat template drops it) with its tool results. The original turn's tool
call is kept for comparison.

Targets: ~12 cut points spread over depths 20K-215K, at most 3 per session, nearest candidate by the
prompt size pi recorded (usage input + cacheRead).

Requests and original calls go to OUT_DIR (local disk only). The manifest written to MANIFEST holds
only session file names, entry ids, depths, tool names and SHA-256 hashes, no transcript text.

Usage: python3 -I replay_build.py SESSIONS_DIR OUT_DIR MANIFEST_JSON
"""
import glob, hashlib, json, os, sys

SESS, OUT, MAN = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
TARGETS = [20000, 40000, 60000, 80000, 100000, 120000, 140000, 160000, 180000, 200000, 210000, 218000]


def text_of(parts):
    if isinstance(parts, str): return parts, False
    out, img = [], False
    for p in parts or []:
        if p.get("type") == "text": out.append(p.get("text", ""))
        elif p.get("type") == "image": img = True
    return "\n".join(out), img


candidates = []
for f in sorted(glob.glob(os.path.join(SESS, "--Users-matthijs-Projects-death-rally--", "2026-11-*.jsonl"))):
    rows = [json.loads(l) for l in open(f)]
    system, tools, msgs, has_img = None, None, [], False
    for r in rows:
        if r["type"] == "compaction": break
        if r["type"] == "custom_message":
            msgs.append({"role": "user", "content": r.get("content") or ""}); continue
        if r["type"] != "message": continue
        m = r["message"]; role = m.get("role")
        if role == "system":
            # pi keeps the prompt in sections (preamble, tools, rules, docs, addendum, project_context,
            # skills, cwd, mcp_servers) and leaves `content` empty; joined in stored order. Checked
            # against pi's recorded prompt size by replay_run.py's count_tokens comparison.
            system = m.get("content") or "\n\n".join(v for v in (m.get("sections") or {}).values() if v); tools = [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                                                                   "parameters": t.get("parameters", {})}} for t in m.get("toolsAdded") or []]
        elif role == "user":
            t, img = text_of(m.get("content")); has_img |= img; msgs.append({"role": "user", "content": t})
        elif role == "assistant":
            calls = [p for p in m.get("content") or [] if p.get("type") == "toolCall"]
            u = m.get("usage") or {}; depth = (u.get("input") or 0) + (u.get("cacheRead") or 0)
            if calls and system and not has_img and depth > 0:
                candidates.append({"session": os.path.basename(f), "entry": r["id"], "depth": depth,
                                   "request": {"messages": [{"role": "system", "content": system}] + [dict(x) for x in msgs], "tools": tools},
                                   "original": [{"name": c["name"], "arguments": c.get("arguments")} for c in calls]})
            text = "\n".join(p.get("text", "") for p in m.get("content") or [] if p.get("type") == "text")
            a = {"role": "assistant", "content": text}
            if calls:
                a["tool_calls"] = [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": json.dumps(c.get("arguments") or {})}} for c in calls]
            msgs.append(a)
        elif role == "toolResult":
            t, img = text_of(m.get("content")); has_img |= img
            msgs.append({"role": "tool", "tool_call_id": m.get("toolCallId"), "content": t})
picked, per_session = [], {}
for t in TARGETS:
    pool = sorted((c for c in candidates if per_session.get(c["session"], 0) < 3 and c not in picked), key=lambda c: abs(c["depth"] - t))
    if pool and abs(pool[0]["depth"] - t) < 15000:
        picked.append(pool[0]); per_session[pool[0]["session"]] = per_session.get(pool[0]["session"], 0) + 1
picked.sort(key=lambda c: (c["session"], c["depth"]))  # same-session cuts in order: later ones reuse cached prefixes
manifest = []
for i, c in enumerate(picked):
    cid = f"cut{i:02d}"
    body = json.dumps(c["request"], sort_keys=True).encode()
    json.dump(c["request"], open(os.path.join(OUT, cid + ".request.json"), "w"))
    json.dump(c["original"], open(os.path.join(OUT, cid + ".original.json"), "w"))
    manifest.append({"id": cid, "session": c["session"], "entry": c["entry"], "original_prompt_tokens": c["depth"], "messages": len(c["request"]["messages"]),
                     "tools": len(c["request"]["tools"]), "request_sha256": hashlib.sha256(body).hexdigest(),
                     "original_tools_called": [o["name"] for o in c["original"]],
                     "original_args_sha256": hashlib.sha256(json.dumps([o["arguments"] for o in c["original"]], sort_keys=True).encode()).hexdigest()})
json.dump({"candidates_considered": len(candidates), "cuts": manifest}, open(MAN, "w"), indent=1)
print(json.dumps({"candidates": len(candidates), "picked": [(m["id"], m["session"][:16], m["original_prompt_tokens"], m["original_tools_called"]) for m in manifest]}, indent=0))
