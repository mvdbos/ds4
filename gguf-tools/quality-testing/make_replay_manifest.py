#!/usr/bin/env python3
"""Build a score_official manifest from real agent sessions in ds4 KV checkpoints.

ds4-server disk checkpoints (KVC files) store the rendered chat text of the
prefix they cache. This tool picks the longest checkpoint per distinct session
that matches --match (e.g. a project path), then cuts each transcript at
real assistant turns near the requested depths:

  call   prompt = history + that turn's thinking + "<tool_call>\\n"
         continuation = the recorded tool call body (tool choice + arguments)
  think  prompt = history + "<|im_start|>assistant\\n<think>\\n"
         continuation = the start of the recorded reasoning

Continuations stop before special tokens and are capped at --max-chars, so
the scorer tokenizes them the same way the model emitted them. Run
score_official with --rendered-prompt. The output contains private session
text: keep it outside the repository.

Example:
  python3 -I gguf-tools/quality-testing/make_replay_manifest.py \
    --match Projects/death-rally --sessions 6 --depths 60k,140k,220k \
    --think-depths 220k --out-dir ~/.cache/ds4-yarn-eval/replay
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

HEADER = 48
ASSISTANT = "<|im_start|>assistant\n"
THINK_OPEN = "<think>\n"
THINK_CLOSE = "</think>"
CALL_OPEN = "<tool_call>\n"
CALL_CLOSE = "</tool_call>"
IM_END = "<|im_end|>"


def parse_count(text: str) -> int:
    text = text.strip().lower()
    return int(float(text[:-1]) * 1000) if text.endswith("k") else int(text)


def read_checkpoint(path: Path) -> tuple[int, str] | None:
    with path.open("rb") as fp:
        head = fp.read(HEADER + 4)
        if len(head) < HEADER + 4 or head[:3] != b"KVC":
            return None
        tokens = struct.unpack_from("<I", head, 8)[0]
        n = struct.unpack_from("<I", head, HEADER)[0]
        text = fp.read(n).decode("utf-8", errors="replace")
    return tokens, text


def trim(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    cut = text.rfind("\n", 0, max_chars)
    return text[: cut if cut > max_chars // 2 else max_chars]


def find_turn(text: str, start_char: int, want_call: bool) -> int | None:
    """Index of the first assistant turn at or after start_char that has
    thinking and (for calls) a tool call."""
    pos = text.find(ASSISTANT, start_char)
    while pos >= 0:
        body_start = pos + len(ASSISTANT)
        end = text.find(IM_END, body_start)
        body = text[body_start: end if end >= 0 else len(text)]
        if end >= 0 and body.startswith(THINK_OPEN) and THINK_CLOSE in body:
            if not want_call or CALL_OPEN in body:
                return pos
        pos = text.find(ASSISTANT, body_start)
    return None


def make_case(text: str, turn: int, kind: str, max_chars: int) -> tuple[str, str] | None:
    body_start = turn + len(ASSISTANT)
    end = text.find(IM_END, body_start)
    body = text[body_start:end]
    if kind == "think":
        close = body.find(THINK_CLOSE)
        cont = body[len(THINK_OPEN):close]
        prompt = text[:body_start] + THINK_OPEN
    else:
        call = body.find(CALL_OPEN)
        close = body.find(CALL_CLOSE, call)
        if close < 0:
            return None
        prompt = text[:body_start] + body[: call + len(CALL_OPEN)]
        cont = body[call + len(CALL_OPEN): close]
    cont = trim(cont, max_chars)
    if len(cont.strip()) < 20 or "<|" in cont:
        return None
    return prompt, cont


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kv-dir", default="~/.cache/ds4-q38fn-kv")
    ap.add_argument("--match", required=True, help="text a session must contain")
    ap.add_argument("--sessions", type=int, default=6)
    ap.add_argument("--depths", default="60k,140k,220k", help="call cut depths (tokens)")
    ap.add_argument("--think-depths", default="220k", help="think cut depths; empty for none")
    ap.add_argument("--max-chars", type=int, default=2000)
    ap.add_argument("--min-tokens", type=int, default=200000,
                    help="only use sessions whose checkpoint reaches this many tokens")
    ap.add_argument("--window", type=int, default=30000,
                    help="max tokens a cut may land past its requested depth")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    depths = [parse_count(x) for x in args.depths.split(",") if x]
    think_depths = [parse_count(x) for x in args.think_depths.split(",") if x]

    sessions: dict[str, tuple[int, str, str]] = {}
    for path in sorted(Path(args.kv_dir).expanduser().glob("*.kv")):
        got = read_checkpoint(path)
        if not got:
            continue
        tokens, text = got
        if tokens < args.min_tokens or args.match not in text[:200000]:
            continue
        first_user = text.find("<|im_start|>user")
        key = hashlib.sha1(text[: text.find(IM_END, first_user) + 1].encode()).hexdigest()
        if key not in sessions or tokens > sessions[key][0]:
            sessions[key] = (tokens, text, path.name)
    picked = sorted(sessions.values(), key=lambda s: -s[0])[: args.sessions]
    if not picked:
        sys.exit("no matching sessions found")

    out = Path(args.out_dir).expanduser()
    (out / "prompts").mkdir(parents=True, exist_ok=True)
    (out / "continuations").mkdir(parents=True, exist_ok=True)
    rows, meta = [], []
    for si, (tokens, text, name) in enumerate(picked):
        chars_per_token = len(text) / tokens
        used = set()
        plan = [(d, "call") for d in depths] + [(d, "think") for d in think_depths]
        for depth, kind in plan:
            turn = find_turn(text, int(depth * chars_per_token), kind == "call")
            if turn is not None and turn / chars_per_token > depth + args.window:
                turn = None  # nearest usable turn is too far past the requested depth
            if turn is not None and (turn, kind) in used:
                turn = None
            case = make_case(text, turn, kind, args.max_chars) if turn is not None else None
            if not case:
                print(f"session {si}: no usable {kind} turn near {depth}", file=sys.stderr)
                continue
            prompt, cont = case
            used.add((turn, kind))
            cid = f"s{si}_{kind}_{depth // 1000}k"
            (out / "prompts" / f"{cid}.txt").write_text(prompt, encoding="utf-8")
            (out / "continuations" / f"{cid}.txt").write_text(cont, encoding="utf-8")
            rows.append(f"{cid}\t{out / 'prompts' / (cid + '.txt')}\t"
                        f"{out / 'continuations' / (cid + '.txt')}\t")
            est = int(len(prompt) / chars_per_token)
            meta.append({"id": cid, "checkpoint": name, "kind": kind,
                         "target_depth": depth, "est_prompt_tokens": est,
                         "continuation_chars": len(cont)})
            print(f"{cid}: ~{est} prompt tokens, {len(cont)} continuation chars")
    (out / "manifest.tsv").write_text(
        "# id\tprompt_file\tcontinuation_file\tresponse_file\n" + "\n".join(rows) + "\n")
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"wrote {len(rows)} cases from {len(picked)} sessions to {out / 'manifest.tsv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
