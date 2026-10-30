#!/usr/bin/env python3
"""Production decode speed from the managed Qwen server log, by build epoch.

  python3 production_decode.py LOG SWITCH [SWITCH...]

LOG is ~/Library/Logs/ds4/ds4-q38fn-server.log. Each SWITCH is
"MMDD HH:MM:SS[=label]", a moment a new build started serving; chunks before
the first switch form the "before" epoch. The server logs one line per decode
chunk with its own rate and the output segment it is in (THINKING, inside a
tool call after DSML_START, or plain text), so rates are compared by segment
and by context depth. Only full chunks (>= 40 tokens) count. Timestamps carry
no year: the log covers one year at most.
"""
import collections, re, statistics, sys

LINE = re.compile(r'^(\d{4}) (\d\d:\d\d:\d\d) ds4-server: chat ctx=(\d+)\.\.(\d+):(\d+) gen=(\d+) (.*?)decoding '
                  r'chunk=([\d.]+) t/s')
BINS = [(0, 32768, '<32K'), (32768, 65536, '32-64K'), (65536, 131072, '64-128K'),
        (131072, 196608, '128-192K'), (196608, 1 << 30, '>=192K')]

log = sys.argv[1]
switches = []
for s in sys.argv[2:]:
    when, _, label = s.partition('=')
    switches.append((when, label or when))
switches.sort()

def epoch(stamp):
    name = 'before'
    for when, label in switches:
        if stamp >= when:
            name = label
    return name

def segment(flags):
    if 'THINKING' in flags:
        return 'reasoning'
    if 'DSML_START' in flags and 'DSML_END' not in flags:
        return 'tool call'
    return 'text'

rates = collections.defaultdict(list)
for line in open(log, errors='replace'):
    m = LINE.match(line)
    if not m:
        continue
    mmdd, hms, _, end, n, _, flags, rate = m.groups()
    if int(n) < 40:
        continue
    bin_name = next(b for lo, hi, b in BINS if lo <= int(end) < hi)
    rates[(epoch(f'{mmdd} {hms}'), segment(flags), bin_name)].append(float(rate))

epochs = ['before'] + [label for _, label in switches]
print(f"{'segment':10s} {'context':9s} " + ' '.join(f'{e:>20s}' for e in epochs) + '   change')
for seg in ('reasoning', 'tool call', 'text'):
    for _, _, b in BINS:
        cells, meds = [], []
        for e in epochs:
            v = rates.get((e, seg, b), [])
            med = statistics.median(v) if v else None
            meds.append(med)
            cells.append(f'{med:7.1f} t/s (n={len(v):5d})' if v else f'{"-":>20s}')
        change = f'{100 * (meds[-1] / meds[0] - 1):+6.1f}%' if meds[0] and meds[-1] else ''
        print(f'{seg:10s} {b:9s} ' + ' '.join(cells) + '   ' + change)
