#!/usr/bin/env python3
"""Multi-needle long-context recall test against a running ds4-server.

Each haystack (ds4 source code or prose) gets seeded, deterministic needles:

  - 8 grid needles at fixed depths: "The deploy key for service NAME is KEY."
  - 2 two-hop pairs: a key needle plus a far-away rename statement, asked
    through the new name.
  - 1 distractor: a near-duplicate service name with its own key, placed next
    to the 50% grid needle.

All questions for one haystack run as a single multi-turn conversation, so the
server only ever appends and never rewinds the large prefix (Qwen's recurrent
state makes rewinds a replay). Questions that a previous answer could leak are
asked against separate needles. Grading is automatic.

Subcommands:
  build   write haystacks and questions to --out-dir for inspection (offline)
  run     calibrate tokens, build, query the server, write JSONL results
  report  print recall grids from one or more JSONL result files

Lengths use k = 1000 tokens, e.g. --lengths 64k,200k,250k,320k,380k.

Example:
  python3 -I gguf-tools/quality-testing/needle_recall.py run \
    --url http://127.0.0.1:8000/v1 --arm B --ctx 393216 \
    --lengths 64k,200k,250k,320k,380k --out ~/.cache/ds4-yarn-eval/p3-B.jsonl
  python3 -I gguf-tools/quality-testing/needle_recall.py report \
    ~/.cache/ds4-yarn-eval/p3-A.jsonl ~/.cache/ds4-yarn-eval/p3-B.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCES = {
    "code": ("ds4.c", "ds4_metal.m", "ds4_server.c"),
    "prose": ("speed-bench/promessi_sposi.txt",),
}
GRID_DEPTHS = (0.05, 0.20, 0.35, 0.50, 0.65, 0.80, 0.90, 0.98)
# (key depth, rename depth): one forward and one backward link.
TWO_HOP = ((0.30, 0.88), (0.75, 0.12))
DISTRACTOR_DEPTH = 0.52
SEED = 3842
TURN_RESERVE = 4096  # question turns and answers on top of the haystack

INTRO = ("Below is a large document. A few short facts about service deploy "
         "keys and service renames are hidden in it. Read it, then answer the "
         "questions that follow.\n\n<document>\n")
OUTRO = "\n</document>\n\n"


def parse_count(text: str) -> int:
    text = text.strip().lower()
    if text.endswith("k"):
        return int(float(text[:-1]) * 1000)
    return int(text)


def service_name(rng: random.Random, taken: set[str]) -> str:
    while True:
        name = ("".join(rng.choice("bcdfghklmnprstvz") + rng.choice("aeiou")
                        for _ in range(2)) + rng.choice("nrsx")
                + "-" + str(rng.randint(2, 9)))
        if name not in taken:
            taken.add(name)
            return name


def key_value(rng: random.Random, taken: set[str]) -> str:
    while True:
        key = str(rng.randint(100000, 999999))
        if key not in taken:
            taken.add(key)
            return key


def plan_needles(length_tokens: int) -> dict:
    """Needles and questions; depends only on the seed and the length."""
    rng = random.Random(SEED + length_tokens)
    names: set[str] = set()
    keys: set[str] = set()
    needles = []  # dicts: depth, text
    services = {}  # name -> key
    singles = []
    for depth in GRID_DEPTHS:
        name, key = service_name(rng, names), key_value(rng, keys)
        services[name] = key
        needles.append({"depth": depth, "text": f"The deploy key for service {name} is {key}."})
        singles.append({"type": "single", "depth": depth, "name": name, "expected": key})
    grid_mid = singles[GRID_DEPTHS.index(0.50)]["name"]
    decoy = grid_mid + "1"
    names.add(decoy)
    decoy_key = key_value(rng, keys)
    services[decoy] = decoy_key
    needles.append({"depth": DISTRACTOR_DEPTH,
                    "text": f"The deploy key for service {decoy} is {decoy_key}."})
    hops = []
    aliases = {}
    for key_depth, alias_depth in TWO_HOP:
        name, key = service_name(rng, names), key_value(rng, keys)
        alias = service_name(rng, names)
        services[name] = key
        aliases[alias] = name
        needles.append({"depth": key_depth, "text": f"The deploy key for service {name} is {key}."})
        needles.append({"depth": alias_depth,
                        "text": f"Service {name} was renamed to {alias}; its deploy key did not change."})
        hops.append({"type": "two_hop", "depth": key_depth, "alias_depth": alias_depth,
                     "name": alias, "expected": key})
    odd = sorted(n for n, k in services.items() if int(k[-1]) % 2 == 1)
    questions = (
        [{"type": "multi_key", "depth": None, "expected": odd}]
        + hops
        + singles
        + [{"type": "distractor", "depth": DISTRACTOR_DEPTH, "name": decoy,
            "expected": decoy_key}]
    )
    return {"needles": needles, "questions": questions, "services": services,
            "aliases": aliases}


def question_text(q: dict) -> str:
    if q["type"] == "multi_key":
        return ("List every service named in the document whose deploy key ends "
                "in an odd digit. Reply with the service names only, comma-separated.")
    if q["type"] == "two_hop":
        return (f"What is the deploy key of the service that is now called {q['name']}? "
                "Reply with the 6-digit key only.")
    return f"What is the deploy key for service {q['name']}? Reply with the 6-digit key only."


def load_source(kind: str) -> str:
    text = "\n".join((REPO / p).read_text(encoding="utf-8", errors="replace")
                     for p in SOURCES[kind])
    return text


def build_haystack(kind: str, source: str, n_chars: int, plan: dict) -> str:
    if n_chars > len(source):
        print(f"WARNING: {kind} source has {len(source)} chars, need {n_chars}; "
              "repeating it", file=sys.stderr)
        source = (source + "\n") * (n_chars // (len(source) + 1) + 1)
    body = source[:n_chars]
    prefix = "// " if kind == "code" else ""
    # Insert from the deepest needle first so earlier offsets stay valid.
    for needle in sorted(plan["needles"], key=lambda n: n["depth"], reverse=True):
        pos = body.find("\n", int(needle["depth"] * len(body)))
        pos = len(body) if pos < 0 else pos + 1
        body = body[:pos] + prefix + needle["text"] + "\n" + body[pos:]
    return INTRO + body + OUTRO


def post_chat(url: str, model: str, messages: list, max_tokens: int,
              timeout: float) -> dict:
    body = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        url.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def calibrate(url: str, model: str, sample: str) -> float:
    def count(text: str) -> int:
        reply = post_chat(url, model, [{"role": "user", "content": text}], 1, 600)
        return int(reply["usage"]["prompt_tokens"])
    return len(sample) / max(1, count("x" + sample) - count("x"))


def grade(q: dict, answer: str, plan: dict) -> float:
    if q["type"] == "multi_key":
        text = answer.lower()
        found = set()
        for name in plan["services"]:
            if re.search(r"(?<![\w-])" + re.escape(name.lower()) + r"(?![\w])", text):
                found.add(name)
        for alias, name in plan["aliases"].items():
            if re.search(r"(?<![\w-])" + re.escape(alias.lower()) + r"(?![\w])", text):
                found.add(name)
        truth = set(q["expected"])
        hit = len(found & truth)
        if not found or not truth:
            return float(found == truth)
        precision, recall = hit / len(found), hit / len(truth)
        return 0.0 if hit == 0 else 2 * precision * recall / (precision + recall)
    numbers = re.findall(r"(?<!\d)\d{6}(?!\d)", answer)
    return float(bool(numbers) and numbers[0] == q["expected"])


def chars_for(length: int, ratio: float) -> int:
    overhead = len(INTRO) + len(OUTRO) + 200 * len(GRID_DEPTHS)
    return max(1000, int(length * ratio) - overhead)


def cmd_build(args) -> int:
    out = Path(args.out_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    for kind in args.haystacks:
        source = load_source(kind)
        for length in args.lengths:
            plan = plan_needles(length)
            hay = build_haystack(kind, source, chars_for(length, args.chars_per_token), plan)
            stem = f"{kind}-{length // 1000}k"
            (out / f"{stem}.txt").write_text(hay, encoding="utf-8")
            qs = [dict(q, question=question_text(q)) for q in plan["questions"]]
            (out / f"{stem}.questions.json").write_text(json.dumps(qs, indent=2) + "\n")
            print(f"{stem}: {len(hay)} chars, ~{int(len(hay) / args.chars_per_token)} tokens, "
                  f"{len(plan['needles'])} needles, {len(qs)} questions")
    return 0


def cmd_run(args) -> int:
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as sink:
        for kind in args.haystacks:
            source = load_source(kind)
            ratio = args.chars_per_token or calibrate(args.url, args.model, source[:40000])
            print(f"[{kind}] {ratio:.3f} chars/token")
            for length in args.lengths:
                if args.ctx and length + TURN_RESERVE > args.ctx:
                    print(f"[{kind}] skip {length}: exceeds ctx {args.ctx}")
                    continue
                plan = plan_needles(length)
                hay = build_haystack(kind, source, chars_for(length, ratio), plan)
                messages = []
                first_prompt_tokens = None
                for i, q in enumerate(plan["questions"]):
                    content = question_text(q)
                    if i == 0:
                        content = hay + content
                    messages.append({"role": "user", "content": content})
                    max_tokens = 256 if q["type"] == "multi_key" else 32
                    t0 = time.time()
                    reply = post_chat(args.url, args.model, messages, max_tokens, args.timeout)
                    elapsed = time.time() - t0
                    answer = reply["choices"][0]["message"].get("content") or ""
                    messages.append({"role": "assistant", "content": answer})
                    usage = reply.get("usage", {})
                    if first_prompt_tokens is None:
                        first_prompt_tokens = usage.get("prompt_tokens")
                    score = grade(q, answer, plan)
                    row = {
                        "arm": args.arm, "haystack": kind, "target_tokens": length,
                        "haystack_tokens": first_prompt_tokens, "turn": i,
                        "type": q["type"], "depth": q.get("depth"),
                        "alias_depth": q.get("alias_depth"),
                        "question": question_text(q), "expected": q["expected"],
                        "answer": answer.strip(), "score": score,
                        "prompt_tokens": usage.get("prompt_tokens"),
                        "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                        "seconds": round(elapsed, 2),
                    }
                    sink.write(json.dumps(row) + "\n")
                    sink.flush()
                    depth = "" if q.get("depth") is None else f" d={q['depth']:.2f}"
                    print(f"[{kind} {length // 1000}k] {q['type']}{depth}: "
                          f"score={score:.2f} cached={row['cached_tokens']} {elapsed:.1f}s")
    return 0


def cmd_report(args) -> int:
    rows = []
    for path in args.files:
        rows += [json.loads(l) for l in Path(path).expanduser().read_text().splitlines() if l]
    groups = sorted({(r["arm"], r["haystack"]) for r in rows})
    for arm, kind in groups:
        sel = [r for r in rows if r["arm"] == arm and r["haystack"] == kind]
        lengths = sorted({r["target_tokens"] for r in sel})
        print(f"\n== arm {arm}, {kind} haystack: single retrieval by depth ==")
        print("length  tokens  " + " ".join(f"{d:>5.2f}" for d in GRID_DEPTHS)
              + "   multi  2hop  decoy")
        for length in lengths:
            at = [r for r in sel if r["target_tokens"] == length]
            cells = []
            for d in GRID_DEPTHS:
                hit = [r["score"] for r in at if r["type"] == "single" and r["depth"] == d]
                cells.append(f"{'  ok ' if hit and hit[0] == 1 else '  -- ' if hit else '     '}")
            multi = [r["score"] for r in at if r["type"] == "multi_key"]
            hop = [r["score"] for r in at if r["type"] == "two_hop"]
            decoy = [r["score"] for r in at if r["type"] == "distractor"]
            toks = at[0].get("haystack_tokens") or 0
            print(f"{length // 1000:>5}k {toks:>7} " + " ".join(cells)
                  + f"   {multi[0] if multi else 0:.2f}  {sum(hop):.0f}/{len(hop)}"
                  + f"   {decoy[0] if decoy else 0:.0f}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--lengths", default="64k,200k,250k,320k,380k",
                       type=lambda s: [parse_count(x) for x in s.split(",")])
        p.add_argument("--haystacks", default="code,prose",
                       type=lambda s: [x for x in s.split(",") if x])

    b = sub.add_parser("build")
    common(b)
    b.add_argument("--out-dir", required=True)
    b.add_argument("--chars-per-token", type=float, default=3.2)

    r = sub.add_parser("run")
    common(r)
    r.add_argument("--url", default="http://127.0.0.1:8000/v1")
    r.add_argument("--model", default="qwen3.8-flash-next-chat")
    r.add_argument("--arm", required=True)
    r.add_argument("--ctx", type=int, default=0, help="skip lengths that cannot fit")
    r.add_argument("--chars-per-token", type=float, default=0.0,
                   help="skip calibration and use this ratio")
    r.add_argument("--timeout", type=float, default=3600)
    r.add_argument("--out", required=True)

    p = sub.add_parser("report")
    p.add_argument("files", nargs="+")

    args = ap.parse_args()
    for kind in getattr(args, "haystacks", []):
        if kind not in SOURCES:
            ap.error(f"unknown haystack {kind!r}; choose from {', '.join(SOURCES)}")
    return {"build": cmd_build, "run": cmd_run, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
