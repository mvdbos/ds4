#!/usr/bin/env python3
"""Compare independent shader state/decode directories exactly; no model execution."""
import argparse
import array
import hashlib
import json
import math
from pathlib import Path


def digest(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(8 << 20), b''):
            h.update(chunk)
    return h.hexdigest()

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('baseline', type=Path)
p.add_argument('candidate', type=Path)
p.add_argument('--frontiers', type=int, nargs='+', required=True)
p.add_argument('--gen-tokens', type=int, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
expected = {'decode-tokens.tsv'}
for f in a.frontiers:
    expected.add(f'frontier_{f:06d}.state.bin')
    expected.update(f'frontier_{f:06d}.decode_{s:03d}.f32' for s in range(1, a.gen_tokens + 1))
report = {'exact': False, 'baseline': str(a.baseline.resolve()), 'candidate': str(a.candidate.resolve()), 'files': {}}
try:
    for folder in (a.baseline, a.candidate):
        observed = {f.name for f in folder.iterdir() if f.is_file()}
        assert observed == expected, f'Unexpected/missing guard files in {folder}: {observed ^ expected}'
    for name in sorted(expected):
        left, right = a.baseline / name, a.candidate / name
        if name.endswith('.f32'):
            for path in (left, right):
                values = array.array('f')
                values.frombytes(path.read_bytes())
                assert len(values) > 0 and all(math.isfinite(v) for v in values), f'Invalid/nonfinite decode logits: {path}'
        size, lh, rh = left.stat().st_size, digest(left), digest(right)
        report['files'][name] = {'bytes': size, 'baseline_sha256': lh, 'candidate_sha256': rh}
        assert size > 0 and size == right.stat().st_size and lh == rh, f'Exact mismatch: {name}'
    tokens = [list(map(int, line.split())) for line in (a.baseline / 'decode-tokens.tsv').read_text().splitlines()]
    assert [(f, s) for f, s, token, pos in tokens] == [(f, s) for f in a.frontiers for s in range(1, a.gen_tokens + 1)], 'Unexpected decode token rows'
    assert all(pos == f + s for f, s, token, pos in tokens), 'Wrong decode frontier positions'
    report['exact'] = True
except (AssertionError, OSError, ValueError) as exc:
    report['failure'] = str(exc)
finally:
    a.output.write_text(json.dumps(report, indent=2) + '\n')
if not report['exact']:
    p.exit(1, report['failure'] + '\n')
print(f'EXACT: {len(expected)} payload/decode files; {a.output}')
