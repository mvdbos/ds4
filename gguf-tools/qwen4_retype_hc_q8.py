#!/usr/bin/env python3
"""Rewrite a qwen4exp GGUF with Q8_0 hyper-connection down/up mixers.

Every hc_*_down / hc_*_up mixer (trunk layers, the final mix and the MTP
head) that is stored as F16 or F32 becomes Q8_0, quantized as ggml's
reference quantize_row_q8_0 does: per 32-value block d = max|x| / 127 stored
as F16, q = round-half-away(x / d). Injection weights stay as they are; the
fused single-token path needs them in F16. Every other tensor and every
metadata value is copied byte for byte, and the change is recorded under
ds4.retype.hc_q8.

  python3 qwen4_retype_hc_q8.py IN.gguf OUT.gguf

This is a precision change. Measure it with gguf-tools/quality-testing before
using the result.
"""
import re
import struct
import sys

import numpy as np

F32, F16, Q8_0 = 0, 1, 8
MIXER = re.compile(r'(^|\.)(hc_(attn|ffn)_(down|up)|output_hc_(down|up)|nextn\.hc_head_(down|up))\.weight$')
NGRAMS = 'per_layer_token_embd.weight'
PAGE = 16384  # Apple silicon page size; ds4 checks sysconf(_SC_PAGESIZE)
CHUNK = 64 << 20


def read_exact(f, n):
    b = f.read(n)
    if len(b) != n:
        raise SystemExit('truncated GGUF')
    return b


class Reader:
    def __init__(self, f):
        self.f = f

    def u32(self): return struct.unpack('<I', read_exact(self.f, 4))[0]
    def u64(self): return struct.unpack('<Q', read_exact(self.f, 8))[0]
    def string(self): return read_exact(self.f, self.u64()).decode()

    def skip_value(self, t):
        size = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
        if t in size:
            return read_exact(self.f, size[t])
        if t == 8:
            return self.string()
        if t == 9:
            at, n = self.u32(), self.u64()
            return [self.skip_value(at) for _ in range(n)]
        raise SystemExit(f'unknown GGUF value type {t}')


def gguf_string(s):
    b = s.encode()
    return struct.pack('<Q', len(b)) + b


def quantize_q8_0(x):
    """ggml quantize_row_q8_0_ref on float32 rows whose length is a multiple of 32."""
    blocks = x.reshape(-1, 32)
    amax = np.abs(blocks).max(axis=1)
    d = (amax / np.float32(127)).astype(np.float32)
    inv = np.where(d != 0, np.float32(1) / np.where(d != 0, d, 1), np.float32(0)).astype(np.float32)
    v = blocks * inv[:, None]
    q = (np.sign(v) * np.floor(np.abs(v) + np.float32(0.5))).astype(np.int8)
    out = np.empty((blocks.shape[0], 34), dtype=np.uint8)
    out[:, :2] = d.astype(np.float16).view(np.uint8).reshape(-1, 2)
    out[:, 2:] = q.view(np.uint8)
    return out.tobytes()


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, 'rb') as f:
        r = Reader(f)
        if read_exact(f, 4) != b'GGUF':
            raise SystemExit('not a GGUF file')
        version, n_tensors, n_kv = r.u32(), r.u64(), r.u64()
        kv_start = f.tell()
        align = 32
        for _ in range(n_kv):
            key, t = r.string(), r.u32()
            v = r.skip_value(t)
            if key == 'general.alignment':
                align = struct.unpack('<I', v)[0]
            if key == 'general.architecture' and v != 'qwen4exp':
                raise SystemExit(f'expected a qwen4exp GGUF, found {v}')
        kv_bytes_len = f.tell() - kv_start
        f.seek(kv_start)
        kv_bytes = read_exact(f, kv_bytes_len)
        tensors = []
        for _ in range(n_tensors):
            name, nd = r.string(), r.u32()
            dims = [r.u64() for _ in range(nd)]
            tensors.append([name, dims, r.u32(), r.u64()])
        data_start = (f.tell() + align - 1) // align * align

        converted = []
        layout = []  # (name, dims, new_type, src_offset, src_bytes, new_bytes)
        for name, dims, t, off in tensors:
            n = int(np.prod(dims, dtype=np.uint64))
            src_bytes = {F32: 4 * n, F16: 2 * n}.get(t)
            if MIXER.search(name) and t in (F16, F32):
                if dims[0] % 32:
                    raise SystemExit(f'{name}: row length {dims[0]} is not a multiple of 32')
                layout.append((name, dims, Q8_0, off, src_bytes, n // 32 * 34, t))
                converted.append(name)
            else:
                layout.append((name, dims, t, off, None, None, t))
        if not converted:
            raise SystemExit('no F16/F32 hyper-connection mixers found')
        # source sizes of copied tensors come from the next tensor offset
        offsets = sorted(off for _, _, _, off in tensors)
        f.seek(0, 2)
        end = f.tell() - data_start
        next_off = {o: (offsets[i + 1] if i + 1 < len(offsets) else end) for i, o in enumerate(offsets)}

        record = struct.pack('<I', 8) + gguf_string(','.join(sorted(converted)))
        new_kv = kv_bytes + gguf_string('ds4.retype.hc_q8') + record
        # Data keeps the source's physical order. The n-gram table must trail
        # every resident weight at a page-aligned file offset (ds4 reads it
        # from disk and never maps it), so it stays last and page-aligned.
        def info_bytes(offsets_by_name):
            b = b''
            for name, dims, t, *_ in layout:
                b += gguf_string(name) + struct.pack('<I', len(dims)) + b''.join(struct.pack('<Q', d) for d in dims)
                b += struct.pack('<IQ', t, offsets_by_name[name])
            return b
        physical = sorted(layout, key=lambda e: e[3])
        if physical[-1][0] != NGRAMS:
            raise SystemExit(f'expected {NGRAMS} to be the last tensor in the file')
        placeholder = {e[0]: 0 for e in layout}
        header_len = len(b'GGUF' + struct.pack('<IQQ', version, n_tensors, n_kv + 1) + new_kv + info_bytes(placeholder))
        data_base = (header_len + align - 1) // align * align
        new_off, plan, cursor = {}, [], 0
        for name, dims, t, off, src_bytes, new_bytes, old_t in physical:
            if name == NGRAMS:
                cursor = (data_base + cursor + PAGE - 1) // PAGE * PAGE - data_base
            size = new_bytes if new_bytes is not None else next_off[off] - off
            new_off[name] = cursor
            plan.append((cursor, off, size, src_bytes, old_t, new_bytes is not None))
            cursor = (cursor + size + align - 1) // align * align
        header = b'GGUF' + struct.pack('<IQQ', version, n_tensors, n_kv + 1) + new_kv + info_bytes(new_off)
        assert len(header) == header_len
        header += b'\0' * (data_base - len(header))

        with open(dst, 'xb') as out:
            out.write(header)
            written = 0
            for dst_off, off, size, src_bytes, old_t, convert in plan:
                if dst_off > written:
                    out.write(b'\0' * (dst_off - written))
                    written = dst_off
                f.seek(data_start + off)
                if convert:
                    raw = read_exact(f, src_bytes)
                    x = np.frombuffer(raw, dtype=np.float16 if old_t == F16 else np.float32).astype(np.float32)
                    out.write(quantize_q8_0(x))
                else:
                    left = size
                    while left:
                        n = min(CHUNK, left)
                        out.write(read_exact(f, n))
                        left -= n
                written += size
                pad = (align - written % align) % align
                out.write(b'\0' * pad)
                written += pad
    print(f'converted {len(converted)} mixers to Q8_0; wrote {dst}')


if __name__ == '__main__':
    main()
