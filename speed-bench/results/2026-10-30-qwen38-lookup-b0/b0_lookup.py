#!/usr/bin/env python3
"""B0: offline prompt-lookup feasibility on recorded Pi sessions (no model run).

For every assistant turn served by ds4 Qwen3.8 Flash Next, rebuild the request
context along the session's parent chain (reset at compactions), tokenize with
the Qwen3.8 tokenizer, and replay the emitted tokens through mlx-serve's lookup
policy (src/mtp_lookup.zig): a 4-gram index over context plus committed output,
the best of the last 8 occurrences by backward agreement, a draft only after
MIN_SUFFIX agreeing tokens, 7 drafts or 14 after a 16-token agreement.
Greedy verification accepts the draft prefix equal to the emitted tokens.

  uv run --with tokenizers python b0_lookup.py TOKENIZER_JSON [SESSIONS_GLOB] > report.json

B0_CAP=N caps every draft at N tokens (default: the 7/14 policy above); the
report's "hist" counts lookup rounds by "drafted/accepted" for cost models.

The context is the concatenated message text rather than the exact chat
template, and tool calls are rendered in Qwen's XML call format; boilerplate
template tokens do not change which spans are copies.
"""
import collections, glob, json, os, sys
from tokenizers import Tokenizer

NGRAM, MIN_SUFFIX, MAX_DRAFT, MAX_DRAFT_STRONG, STRONG_SUFFIX = 4, 8, 7, 14, 16
SUFFIX_CAP, CANDIDATES = 64, 8
CAP = int(os.environ.get('B0_CAP', '0'))
if CAP:
    MAX_DRAFT = MAX_DRAFT_STRONG = CAP

tok = Tokenizer.from_file(sys.argv[1])
pattern = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser('~/.pi/agent/sessions/*/*.jsonl')
enc = lambda s: tok.encode(s, add_special_tokens=False).ids if s else []


def text_of(content):
    if isinstance(content, str):
        return content
    out = []
    for p in content or []:
        t = p.get('type')
        if t == 'text':
            out.append(p.get('text', ''))
        elif t == 'thinking':
            out.append(p.get('thinking', ''))
        elif t == 'toolCall':
            args = p.get('arguments') or {}
            body = ''.join(f"<parameter={k}>\n{v if isinstance(v, str) else json.dumps(v)}\n</parameter>\n"
                           for k, v in args.items())
            out.append(f"<tool_call>\n<function={p.get('name')}>\n{body}</function>\n</tool_call>")
    return '\n'.join(out)


def kind_of(content):
    names = [p.get('name') for p in content or [] if isinstance(p, dict) and p.get('type') == 'toolCall']
    if any(n in ('edit', 'write', 'multiedit', 'apply_patch') for n in names):
        return 'edit/write'
    return 'tool call' if names else 'text'


class Index:
    def __init__(self):
        self.toks, self.next, self.prev = [], {}, []

    def extend(self, ids):
        for t in ids:
            self.toks.append(t)
            n = len(self.toks)
            self.prev.append(-1)
            if n <= NGRAM:
                continue
            key = tuple(self.toks[n - 1 - NGRAM:n - 1])
            self.prev[n - 1] = self.next.get(key, -1)
            self.next[key] = n - 1

    def agreement(self, p, t1):
        toks, suffix, a, b = self.toks, 0, p, len(self.toks) + 1
        while suffix < SUFFIX_CAP and a > 0:
            a -= 1; b -= 1
            if toks[a] != (t1 if b == len(toks) else toks[b]):
                break
            suffix += 1
        return suffix

    def match_best(self, t1, max_draft):
        toks = self.toks
        if len(toks) < NGRAM - 1:
            return None, 0
        p = self.next.get(tuple(toks[-(NGRAM - 1):]) + (t1,), -1)
        best, best_s, seen = None, -1, 0
        while p >= 0 and seen < CANDIDATES:
            s = self.agreement(p, t1)
            if s > best_s:
                best, best_s = p, s
            if s >= SUFFIX_CAP:
                break
            p = self.prev[p] if p < len(self.prev) else -1
            seen += 1
        if best is None:
            return None, 0
        return toks[best:best + max_draft], best_s


def replay(index, out):
    """Rounds over the emitted tokens: each commits its first token plus the
    accepted drafts; the target's token at the first mismatch starts the next."""
    rounds, starts = [], []  # (drafted, accepted) per lookup round, None otherwise; start index
    j = 0
    while j < len(out):
        t1 = out[j]
        draft, suffix = index.match_best(t1, MAX_DRAFT_STRONG)
        acc = 0
        if draft and suffix >= MIN_SUFFIX:
            draft = draft[:MAX_DRAFT_STRONG if suffix >= STRONG_SUFFIX else MAX_DRAFT]
            while acc < len(draft) and j + 1 + acc < len(out) and draft[acc] == out[j + 1 + acc]:
                acc += 1
            rounds.append((len(draft), acc))
        else:
            rounds.append(None)
        starts.append(j)
        index.extend(out[j:j + 1 + acc])
        j += 1 + acc
    return rounds, starts


def main():
    totals = collections.defaultdict(collections.Counter)
    hist = collections.defaultdict(collections.Counter)
    for f in sorted(glob.glob(pattern)):
        rows = [json.loads(l) for l in open(f, errors='replace') if l.strip()]
        if not any(r.get('type') == 'message' and r['message'].get('provider') == 'ds4'
                   and 'qwen3.8' in str(r['message'].get('model', '')).lower() for r in rows):
            continue
        by_id = {r['id']: r for r in rows if 'id' in r}
        cache = {}
        def entry_tokens(r):
            if r['id'] not in cache:
                if r.get('type') == 'message':
                    cache[r['id']] = enc(text_of(r['message'].get('content')))
                elif r.get('type') in ('compaction', 'branch_summary'):
                    cache[r['id']] = enc(r.get('summary', ''))
                else:
                    cache[r['id']] = []
            return cache[r['id']]
        chain_end, index = None, None
        for r in rows:
            if r.get('type') != 'message' or r['message'].get('role') != 'assistant':
                continue
            m = r['message']
            if m.get('provider') != 'ds4' or 'qwen3.8' not in str(m.get('model', '')).lower():
                continue
            # Extend the index with the entries since the previous turn when the
            # chain leads back to it; rebuild after a branch or a compaction.
            chain, p, linked = [], r.get('parentId'), False
            while p and p in by_id:
                if p == chain_end:
                    linked = True
                    break
                e = by_id[p]
                chain.append(e)
                if e.get('type') == 'compaction':
                    break
                p = e.get('parentId')
            if index is None or not linked:
                index = Index()
            for e in reversed(chain):
                index.extend(entry_tokens(e))
            out, seg = [], []
            for part in m.get('content') or []:
                if not isinstance(part, dict):
                    continue
                ids = enc(text_of([part]))
                out += ids
                seg += [part.get('type')] * len(ids)
            cache[r['id']] = out
            chain_end = r['id']
            if not out:
                continue
            kind = kind_of(m.get('content'))
            rounds, starts = replay(index, out)
            for name in set(seg):
                totals['seg:' + name]['tokens'] += seg.count(name)
            for x, j0 in zip(rounds, starts):
                if x:
                    key = 'seg:' + seg[j0]
                    hist[key][f'{x[0]}/{x[1]}'] += 1
                    totals[key]['lookup_rounds'] += 1
                    totals[key]['accepted'] += x[1]
            for key in (kind, 'all'):
                t = totals[key]
                t['turns'] += 1
                t['tokens'] += len(out)
                t['rounds'] += len(rounds)
                for x in rounds:
                    if x:
                        hist[key][f'{x[0]}/{x[1]}'] += 1
                        t['lookup_rounds'] += 1
                        t['drafted'] += x[0]
                        t['accepted'] += x[1]
                        t['lookup_rows'] += x[0] + 1
                        t['lookup_committed'] += 1 + x[1]
            # tool results and the next user message arrive via the chain at the next turn
    print(json.dumps({k: dict(v, hist=dict(hist[k])) for k, v in totals.items()}, indent=2))


if __name__ == '__main__':
    main()
