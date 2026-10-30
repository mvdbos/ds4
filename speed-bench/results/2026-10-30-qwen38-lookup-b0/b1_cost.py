#!/usr/bin/env python3
"""Price prompt-lookup rounds with measured verify widths (B1 sizing).

  python3 b1_cost.py ROWS_DIR MTP_TOK_PER_S REPORT.json [REPORT_CAP.json ...]

ROWS_DIR holds rows-R.csv from ds4-bench prefill chunks of R rows (battery2),
giving the cost of one R-row forward. Tokens that no lookup round covers decode
at the measured production MTP rate. Each report is b0_lookup.py output with
its per-round "drafted/accepted" histogram.

Two policies per report: "always" verifies every lookup the matcher offers;
"gated" verifies only rounds whose tokens per second beat MTP, an upper bound
for any online gate (it knows the acceptance in advance).
"""
import csv, glob, json, os, re, sys

rows_dir, mtp_rate = sys.argv[1], float(sys.argv[2])
cost = {}
for p in glob.glob(os.path.join(rows_dir, 'rows-*.csv')):
    r = int(re.search(r'rows-(\d+)\.csv', p).group(1))
    row = next(csv.DictReader(open(p)))
    cost[r] = r / float(row['prefill_tps'])          # seconds per R-row forward
known = sorted(cost)
def forward(r):
    """Measured cost of an r-row forward, linear between measured widths."""
    if r in cost:
        return cost[r]
    lo = max(k for k in known if k < r) if r > known[0] else known[0]
    hi = min((k for k in known if k > r), default=known[-1])
    if hi == lo:
        return cost[lo] * r / lo
    return cost[lo] + (cost[hi] - cost[lo]) * (r - lo) / (hi - lo)

print('forward ms by rows:', ', '.join(f'{r}:{1e3 * cost[r]:.1f}' for r in known))
print(f'MTP baseline: {mtp_rate:.2f} tok/s')
for path in sys.argv[3:]:
    rep = json.load(open(path))
    print(f'\n{os.path.basename(path)}')
    for kind, t in rep.items():
        n = t['tokens']
        base = n / mtp_rate
        for policy in ('always', 'gated'):
            lk_time, lk_tokens = 0.0, 0
            for key, count in t['hist'].items():
                d, a = map(int, key.split('/'))
                c, tok = forward(d + 1), 1 + a
                if policy == 'gated' and tok / c <= mtp_rate:
                    continue
                lk_time += count * c
                lk_tokens += count * tok
            total = lk_time + (n - lk_tokens) / mtp_rate
            print(f'  {kind:11s} {policy:6s} tokens {n:9d}  lookup-covered {100 * lk_tokens / n:5.1f}%  '
                  f'speed vs MTP {100 * (base / total - 1):+6.1f}%')
