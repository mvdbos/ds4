#!/usr/bin/env python3
"""Build position-shifted copies of a score_official manifest.

Each selected case keeps its first prompt line (the instruction) and gets about
OFFSET tokens of unrelated filler inserted before the rest of the prompt. The
continuation and response paths are reused unchanged, so a score_official run
on the padded manifest scores the same target tokens at a deeper position.

Token counts are estimated from a characters-per-token ratio. Pass
--calibrate-url to measure that ratio on the filler against a running
ds4-server (one short prefill); otherwise --chars-per-token is used.

Example:
  python3 -I gguf-tools/quality-testing/make_padded_manifest.py \
    --cases case_000,case_005,case_011 --offset 360k --ctx 393216 \
    --out-dir ~/.cache/ds4-yarn-eval/pad-360k
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = (
    "gguf-tools/quality-testing/data/qwen38-flash-alibaba-long/manifest.tsv"
)
DEFAULT_FILLER = ("ds4.c", "ds4_metal.m", "ds4_server.c")
FILLER_BEGIN = "[Unrelated reference material begins]\n"
FILLER_END = "\n[Unrelated reference material ends]\n"


def parse_count(text: str) -> int:
    text = text.strip().lower()
    if text.endswith("k"):
        return int(float(text[:-1]) * 1000)
    return int(text)


def prompt_tokens(url: str, model: str, text: str) -> int:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": text}],
        "max_tokens": 1,
        "temperature": 0,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        url.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        return int(json.load(resp)["usage"]["prompt_tokens"])


def calibrate(url: str, model: str, sample: str) -> float:
    base = prompt_tokens(url, model, "x")
    full = prompt_tokens(url, model, "x" + sample)
    return len(sample) / max(1, full - base)


def load_filler(paths: list[str]) -> str:
    parts = []
    for p in paths:
        path = Path(p)
        if not path.is_absolute():
            path = REPO / path
        parts.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(parts)


def take_filler(filler: str, n_chars: int) -> str:
    if n_chars >= len(filler):
        sys.exit(f"filler has {len(filler)} chars, need {n_chars}; add --filler files")
    cut = filler.rfind("\n", 0, n_chars)
    return filler[: cut if cut > 0 else n_chars]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", default=DEFAULT_MANIFEST)
    ap.add_argument("--cases", required=True, help="comma-separated case ids")
    ap.add_argument("--offset", required=True, help="filler tokens, e.g. 120k (k = 1000)")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--filler", nargs="+", default=list(DEFAULT_FILLER),
                    help="filler files, relative to the repo root")
    ap.add_argument("--chars-per-token", type=float, default=3.2)
    ap.add_argument("--calibrate-url", help="e.g. http://127.0.0.1:8000/v1")
    ap.add_argument("--model", default="qwen3.8-flash-next-chat")
    ap.add_argument("--ctx", type=int, default=0,
                    help="warn when a padded prompt plus 4K may not fit this ctx")
    args = ap.parse_args()

    offset = parse_count(args.offset)
    wanted = [c.strip() for c in args.cases.split(",") if c.strip()]
    manifest = Path(args.manifest)
    if not manifest.is_absolute():
        manifest = REPO / manifest
    rows = {}
    header = None
    for line in manifest.read_text().splitlines():
        if line.startswith("#"):
            header = line
            continue
        if line.strip():
            fields = line.split("\t")
            rows[fields[0]] = fields
    missing = [c for c in wanted if c not in rows]
    if missing:
        sys.exit(f"cases not in manifest: {', '.join(missing)}")

    filler_all = load_filler(args.filler)
    ratio = args.chars_per_token
    if args.calibrate_url:
        ratio = calibrate(args.calibrate_url, args.model, take_filler(filler_all, 40000))
        print(f"calibrated {ratio:.3f} chars/token on the filler")
    filler = take_filler(filler_all, int(offset * ratio)) if offset > 0 else ""

    out = Path(args.out_dir).expanduser()
    (out / "prompts").mkdir(parents=True, exist_ok=True)
    out_rows = []
    meta = {"offset_tokens": offset, "chars_per_token": ratio,
            "filler_files": args.filler, "filler_chars": len(filler), "cases": {}}
    for case in wanted:
        fields = rows[case]
        prompt_path = Path(fields[1])
        if not prompt_path.is_absolute():
            prompt_path = REPO / prompt_path
        prompt = prompt_path.read_text(encoding="utf-8")
        first, sep, rest = prompt.partition("\n")
        if filler:
            padded = first + sep + FILLER_BEGIN + filler + FILLER_END + rest
        else:
            padded = prompt
        dst = out / "prompts" / f"{case}.txt"
        dst.write_text(padded, encoding="utf-8")
        est = int(len(padded) / ratio)
        meta["cases"][case] = {"chars": len(padded), "est_tokens": est}
        if args.ctx and est + 4096 > args.ctx:
            print(f"WARNING: {case} estimated {est} tokens; may not fit ctx {args.ctx}")
        cols = [case, str(dst)]
        for p in fields[2:]:
            cols.append(str(REPO / p) if p and not Path(p).is_absolute() else p)
        out_rows.append("\t".join(cols))

    text = (header + "\n" if header else "") + "\n".join(out_rows) + "\n"
    (out / "manifest.tsv").write_text(text)
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"wrote {out / 'manifest.tsv'} ({len(out_rows)} cases, "
          f"~{offset} filler tokens at {ratio:.3f} chars/token)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
