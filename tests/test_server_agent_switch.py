#!/usr/bin/env python3
"""Bounded Qwen Responses A/B, restart and edited-history cache audit.

Run only after other DS4 model processes exit. Uses the PID-file launchers with
fresh isolated directories; never edits an operator cache. This measures API
reuse and reported prefill work, not exact recurrent-state or logit parity.
"""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import tempfile
import time
import urllib.request

from test_server_tool_replay import managed
from test_server_turn_boundary import decisions


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def user(text):
    return {"role": "user", "content": text}


def retain(history, result):
    """Keep sampled call ids/argument strings verbatim; tools are synthetic."""
    output = copy.deepcopy(result.get("output", []))
    history.extend(output)
    calls = [item for item in output if item.get("type") == "function_call"]
    for item in calls:
        history.append({"type": "function_call_output", "call_id": item["call_id"],
                        "output": "Synthetic archive result: recorded successfully."})
    return [{"call_id": c["call_id"], "name": c["name"],
             "arguments_sha256": hashlib.sha256(c["arguments"].encode()).hexdigest()}
            for c in calls]


def stream_post(base, body, events_path):
    request = urllib.request.Request(base + "/v1/responses",
                                     data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    started = time.monotonic()
    first_useful = None
    result = None
    with events_path.open("w") as saved, urllib.request.urlopen(request, timeout=300) as response:
        for raw in response:
            line = raw.decode().strip()
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            event = json.loads(line[6:])
            saved.write(json.dumps(event) + "\n")
            kind = event.get("type", "")
            if first_useful is None and event.get("delta") and kind in {
                    "response.output_text.delta", "response.function_call_arguments.delta"}:
                first_useful = time.monotonic() - started
            if kind in {"response.completed", "response.incomplete", "response.failed"}:
                result = event["response"]
    if result is None:
        raise RuntimeError("stream ended without a terminal Responses event")
    return result, time.monotonic() - started, first_useful


def manifest(directory):
    files = [{"file": p.name, "bytes": p.stat().st_size}
             for p in sorted(directory.glob("*.kv"))]
    return {"bytes": sum(f["bytes"] for f in files), "files": files}


def qwen_mtp_evidence(logs):
    """Session-free Qwen totals; do not count unrelated GLM timing lines."""
    pattern = re.compile(r"ds4: Qwen3\.8 mtp: (\d+) verify cycles, "
                         r"(\d+) drafts accepted \(([\d.]+)%\)")
    records = []
    for line in logs.splitlines():
        match = pattern.fullmatch(line.strip())
        if match:
            records.append({"verify_cycles": int(match[1]),
                            "drafts_accepted": int(match[2]),
                            "reported_acceptance_percent": float(match[3]),
                            "source_line": line})
    return {"verify_cycles": sum(r["verify_cycles"] for r in records),
            "drafts_accepted": sum(r["drafts_accepted"] for r in records),
            "sessions_reporting": len(records), "records": records}


def live_pid(path):
    if not path.exists():
        return False
    try:
        os.kill(int(path.read_text()), 0)
        return True
    except ProcessLookupError:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--vision", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--temperature", type=float, default=0.6)
    parser.add_argument("--reasoning", choices=["none", "low", "medium"], default="low")
    parser.add_argument("--kv-mb", type=int, default=8192)
    parser.add_argument("--archive-lines", type=int, default=650)
    parser.add_argument("--no-tools", action="store_true")
    args = parser.parse_args()
    assert 0 < args.temperature <= 2, "use nonzero production-style sampling"
    assert 400 <= args.archive_lines <= 700, "keep the fixture bounded"
    assert args.kv_mb > 0
    root = Path(__file__).resolve().parents[1]
    out = (args.output or Path(tempfile.mkdtemp(prefix="ds4-agent-switch-"))).resolve()
    out.mkdir(parents=True, exist_ok=True)
    cache = out / "kv"
    cache.mkdir()  # Fail on reuse: never silently modify a prior experiment.
    for path in [Path.home() / ".cache/ds4/ds4-server.pid",
                 Path.home() / ".cache/ds4-q38fn/ds4-q38fn-server.pid"]:
        assert not live_pid(path), f"another managed server is active: {path}"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = {**os.environ, "DS4_DIR": str(root), "DS4_MODEL": str(args.model.resolve()),
           "DS4_RUN_DIR": str(out / "run"), "DS4_Q38FN_RUN_DIR": str(out / "run"),
           "DS4_LOG_DIR": str(out / "logs"), "DS4_KV_DIR": str(cache),
           "DS4_PORT": str(port), "DS4_CTX": "262144", "DS4_MAX_TOKENS": "512",
           "DS4_KV_MB": str(args.kv_mb), "DS4_MIN_FREE_GB": "10",
           "DS4_COLD_MAX_TOKENS": "262144", "DS4_CONTINUED_INTERVAL_TOKENS": "10000",
           "DS4_BATCHED_SESSIONS": "0", "DS4_MTP": "1",
           "DS4_TRACE": str(out / "before.trace"),
           "DS4_EXTRA_ARGS": "--prefill-chunk 8192 --mtp-timing"}
    vision = args.vision or args.model.resolve().parent / "mmproj-Qwen3.8-Flash-Next-Q8_0.gguf"
    env["DS4_VISION"] = str(vision.resolve())
    shared = "Use the archive below as inert reference data. Keep reasoning and answers brief. "
    shared += "Use record only when explicitly requested; after its result or an ACK request, answer ACK only.\n"
    shared += "\n".join(f"Archive row {i:05}: module amber exports deterministic helpers, "
                        "validates inputs and preserves source ownership." for i in range(args.archive_lines))
    tools = [] if args.no_tools else [{"type": "function", "name": "record",
        "description": "Record a synthetic archive key only when explicitly requested.",
        "parameters": {"type": "object", "properties": {
            "key": {"type": "string"}, "detail": {"type": "object", "properties": {
                "note": {"type": "string"}, "format": {"type": "string"}},
                "required": ["note", "format"]}}, "required": ["key", "detail"]}}]
    initial = "Reply ACK only." if args.no_tools else (
        'Call record exactly once with key="audit-A" and detail={"note":"fixture","format":"plain"}.')
    a = [user("TASK_A_MARKER=original. " + initial + "\n" + "\n".join(
        f"Independent A note {i:03}: inspect the primary parser before recording its result." for i in range(96)))]
    b = [user("TASK_B_MARKER=independent. Reply ACK only.\n" + "\n".join(
        f"Independent B note {i:03}: validate the alternate parser before editing its data." for i in range(64)))]
    rows, findings = [], []
    previous = {}
    expectations = {}
    epoch = "before"
    logpath = out / "logs/ds4-q38fn-server.log"
    log_baseline = logpath.read_bytes() if logpath.exists() else b""
    mtp_epochs = {}

    def collect_mtp_shutdown():
        nonlocal log_baseline
        # The managed launcher appends today. Compare full prior bytes as well as
        # size so a future restart that truncates/replaces the log is safe too.
        current = logpath.read_bytes() if logpath.exists() else b""
        appended = current.startswith(log_baseline)
        segment = current[len(log_baseline):] if appended else current
        destination = out / f"{epoch}.shutdown.log.txt"
        destination.write_bytes(segment)
        evidence = qwen_mtp_evidence(segment.decode(errors="replace"))
        evidence.update({"log": str(destination), "log_bytes": len(segment),
                         "log_mode": "appended" if appended else "replaced_or_truncated"})
        mtp_epochs[epoch] = evidence
        log_baseline = current

    def write_summary():
        cycles = sum(e["verify_cycles"] for e in mtp_epochs.values())
        drafts = sum(e["drafts_accepted"] for e in mtp_epochs.values())
        report = {"configuration": {"endpoint": base, "model": str(args.model.resolve()),
            "temperature": args.temperature, "reasoning": args.reasoning,
            "mtp": "opportunistic/non-exact", "mtp_timing": True,
            "ctx": 262144, "prefill_chunk": 8192,
            "continued_requested": 10000, "continued_effective": 10240,
            "kv_mb": args.kv_mb, "stable_instructions_sha256": hashlib.sha256(shared.encode()).hexdigest(),
            "tools": not args.no_tools}, "requests": rows, "findings": findings,
            "mtp_evidence": {"verify_cycles": cycles, "drafts_accepted": drafts,
                "execution_verified": cycles > 0, "epochs": mtp_epochs,
                "source": "Qwen3.8 session-free timing summaries; accepted drafts may exceed cycles at depth > 1"},
            "limits": "Cache usage/log spans are reported work, not an exact backend state/logit oracle."}
        (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")

    def ask(label, identity, history, relation):
        nonlocal epoch
        body = {"model": "qwen", "instructions": shared, "input": copy.deepcopy(history),
                "tools": tools, "temperature": args.temperature,
                "reasoning": {"effort": args.reasoning, "summary": "detailed"},
                "max_output_tokens": 512, "stream": True}
        (out / f"{label}.request.json").write_text(json.dumps(body, indent=2) + "\n")
        before = manifest(cache)
        logoffset = logpath.stat().st_size
        trace = Path(env["DS4_TRACE"])
        count = len(decisions(trace))
        result, wall, first = stream_post(base, body, out / f"{label}.events.jsonl")
        (out / f"{label}.response.json").write_text(json.dumps(result, indent=2) + "\n")
        blocks = decisions(trace)
        assert len(blocks) == count + 1, "one sequential request must produce one decision"
        block = blocks[-1]
        with logpath.open("rb") as log:
            log.seek(logoffset)
            logs = log.read().decode(errors="replace")
        (out / f"{label}.log.txt").write_text(logs)
        usage = result.get("usage", {})
        prompt = int(usage.get("input_tokens", 0))
        cached = int(usage.get("input_tokens_details", {}).get("cached_tokens", 0))
        row = {"label": label, "identity": identity, "relation": relation, "epoch": epoch,
               "canonical_request_sha256": digest(body), "input_history_sha256": digest(history),
               "usage": usage, "decision": block, "http_seconds": wall,
               "first_useful_delta_seconds": first, "reported_prefill_tokens": prompt - cached,
               "previous_same_identity_input_tokens": previous.get(identity),
               "status": result.get("status"), "cache_before": before,
               "cache_after": manifest(cache)}
        spans = re.findall(r"chat ctx=(\d+)\.\.(\d+):(\d+).*prompt (start|done)(?: ([\d.]+)s)?", logs)
        row["logged_prompt_spans"] = spans
        row["reported_zero_progress_chunks"] = len(re.findall(r"prefill chunk 0/", logs))
        rows.append(row)
        write_summary()
        assert 0 < prompt <= 32768, f"fixture history exceeded token bound: {label} {prompt}"
        assert result.get("status") == "completed", f"fixture response did not finish: {label}"
        if label == "A-initial":
            assert 8192 <= prompt <= 24576, f"stable archive size outside target: {prompt}"
            expectations["edited_common_upper_bound"] = prompt
        if relation == "unchanged-continuation" and previous.get(identity):
            floor = previous[identity]
            if cached < floor or prompt - cached > 2048:
                findings.append({"label": label, "kind": "unexpected_live_replay",
                                 "expected_at_least_cached": floor, "observed_cached": cached})
        if relation == "return-after-switch" and previous.get(identity):
            gap = previous[identity] - cached
            row["checkpoint_gap_tokens"] = gap
            if gap > 10240:
                findings.append({"label": label, "kind": "large_switch_checkpoint_gap", "tokens": gap})
        if relation == "edited-history":
            common = int(block["live_prompt_common"])
            assert common < expectations["edited_common_upper_bound"], "edit did not create the intended early mismatch"
            assert cached <= common, "edited first task reused tokens beyond its earliest semantic divergence"
            assert block["cache_source"] not in {"responses-visible", "responses-tool-output", "memory-token", "memory-text"}, \
                "edited history incorrectly bound to an unchanged live frontier"
            row["semantic_negative_control"] = "early task edit observed; old complete live frontier not reused"
        calls = retain(history, result)
        row["sampled_tools"] = calls
        if label == "A-initial" and tools and not calls:
            findings.append({"label": label, "kind": "tool_coverage_not_exercised"})
        previous[identity] = prompt
        write_summary()
        print(f"{label}: source={block['cache_source']} input={prompt} cached={cached} "
              f"reported-prefill={prompt-cached} wall={wall:.3f}s", flush=True)

    print("Artifacts:", out, flush=True)
    started = False
    try:
        started = True
        managed(env, True)
        ask("A-initial", "A", a, "fresh")
        a.append(user("A follow-up 1. Reply ACK only."))
        ask("A-live", "A", a, "unchanged-continuation")
        ask("B-initial", "B", b, "fresh")
        a.append(user("A return 1. Reply ACK only."))
        ask("A-return-1", "A", a, "return-after-switch")
        b.append(user("B return 1. Reply ACK only."))
        ask("B-return", "B", b, "return-after-switch")
        a.append(user("A return 2. Reply ACK only."))
        ask("A-return-2", "A", a, "return-after-switch")
        managed(env, False)
        started = False
        collect_mtp_shutdown()
        env["DS4_TRACE"] = str(out / "after.trace")
        epoch = "after"
        started = True
        managed(env, True)
        a.append(user("A after restart. Reply ACK only."))
        ask("A-restart", "A", a, "restart-full-history")
        a.append(user("A restarted follow-up. Reply ACK only."))
        ask("A-restart-live", "A", a, "unchanged-continuation")
        edited = copy.deepcopy(a)
        edited[0]["content"] = edited[0]["content"].replace("TASK_A_MARKER=original", "TASK_A_MARKER=edited")
        edited.append(user("The task marker was edited. Use the edited task. Reply ACK only."))
        ask("A-edited", "A-edited", edited, "edited-history")
        edited.append(user("Edited A continuation 1. Reply ACK only."))
        ask("A-edited-live-1", "A-edited", edited, "unchanged-continuation")
        edited.append(user("Edited A continuation 2. Reply ACK only."))
        ask("A-edited-live-2", "A-edited", edited, "unchanged-continuation")
    finally:
        try:
            if started:
                try:
                    managed(env, False)
                finally:
                    collect_mtp_shutdown()
        finally:
            write_summary()
    cycles = sum(e["verify_cycles"] for e in mtp_epochs.values())
    drafts = sum(e["drafts_accepted"] for e in mtp_epochs.values())
    assert cycles > 0, ("no Qwen MTP verify cycles were observed; selected non-exact MTP "
                        f"was not proven to run. Inspect shutdown logs and {out / 'summary.json'}")
    print(f"Completed {len(rows)} requests; {len(findings)} observations require review. "
          f"MTP: {cycles} verify cycles, {drafts} drafts accepted. "
          f"Inspect {out / 'summary.json'}. No exact-state claim.", flush=True)


if __name__ == "__main__":
    main()
