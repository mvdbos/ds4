#!/usr/bin/env python3
"""Offline E4 attribution. Never loads a model or claims simulated cache gains."""
import argparse
import collections
import json
from pathlib import Path

ROW_BYTES = 320
SLOT_METADATA_BYTES = 32
HEADER_BYTES = 4096
WAYS = 4
TABLE_FIELDS = ('stat_valid', 'dev', 'ino', 'file_size', 'mtime_ns', 'offset', 'rows', 'width', 'type')


def namespace(event, generation):
    table = event.get('table')
    if not isinstance(table, dict) or any(k not in table for k in TABLE_FIELDS):
        raise ValueError('read event missing explicit table identity')
    if not table['stat_valid']:
        raise ValueError('cannot safely simulate cache with invalid table stat')
    if table['width'] != 160:
        raise ValueError('E4 raw320B cache requires width=160')
    if not event.get('model_instance'):
        raise ValueError('read event missing model_instance')
    # generation isolates independent processes, even if a pointer/address is reused.
    return (str(generation) + ':' + str(event.get('model_generation', 'single-engine-lifetime')), str(event['model_instance']), tuple(table[k] for k in TABLE_FIELDS))


def read_sequence(event, complete=True):
    """Recover attempted row calls, preserving dedup partition boundaries.

    Partitions run concurrently; part-index concatenation is deterministic, not
    an observed inter-thread ordering. Failed partitions use attempted prefixes.
    """
    rows = event.get('rows')
    if not event.get('rows_valid', True) or not isinstance(rows, list):
        raise ValueError('missing valid full request row array')
    if event.get('count', len(rows)) != len(rows):
        raise ValueError('request count mismatch')
    if any(type(r) is not int or r < 0 or r > 0xffffffff for r in rows):
        raise ValueError('row IDs must be uint32')
    if event.get('partitions_lost', False):
        raise ValueError('partition trace was truncated')
    parts = event.get('partitions', [])
    if not parts:
        calls = event.get('row_calls', len(rows))
        if not 0 <= calls <= len(rows):
            raise ValueError('invalid serial row_calls')
        return rows[:calls]
    result = []
    batches = {}
    coverage = collections.defaultdict(list)
    for p in sorted(parts, key=lambda p: (p['off'], p['begin'])):
        off, begin, end = p['off'], p['begin'], p['end']
        if off not in batches:
            batches[off] = sorted(rows[off:off + 4096])
        batch = batches[off]
        if not 0 <= begin <= end <= len(batch):
            raise ValueError('invalid sorted partition boundary')
        coverage[off].append((begin, end))
        unique = list(dict.fromkeys(batch[begin:end]))
        calls = p.get('row_calls', len(unique))
        if not 0 <= calls <= len(unique):
            raise ValueError('invalid partition row_calls')
        result.extend(unique[:calls])
    for off, ranges in coverage.items():
        frontier = 0
        for begin, end in ranges:
            if begin != frontier:
                raise ValueError('overlap or gap in partition coverage')
            frontier = end
        if frontier != len(batches[off]):
            raise ValueError('incomplete partition coverage')
    expected = list(range(0, len(rows), 4096))
    if sorted(coverage) != (expected if complete else expected[:len(coverage)]):
        raise ValueError('missing request batch')
    if event.get('row_calls', len(result)) != len(result):
        raise ValueError('aggregate row_calls mismatch')
    return result


class Cache:
    """Sparse Python representation of a hypothetical fixed C slot array.

    C layout estimate: 320B raw row + 32B tags (row,valid,namespace generation,
    table identifier) and LRU stamp; 4096B header includes lock/control state.
    Actual Python memory is intentionally not the experimental cache budget.
    """
    def __init__(self, budget_bytes, ways=WAYS):
        self.budget = budget_bytes
        self.ways = ways
        self.set_count = max(0, (budget_bytes - HEADER_BYTES) // ((ROW_BYTES + SLOT_METADATA_BYTES) * ways))
        self.sets = {}
        self.active_namespace = None
        self.namespace_resets = 0
        self.hits = self.misses = 0
        self.evictions = 0

    def set_index(self, key):
        # Stable hash rather than Python's randomized hash. Partitioned per model.
        row = key[-1]
        row ^= row >> 16
        row = (row * 0x7feb352d) & 0xffffffff
        row ^= row >> 15
        row = (row * 0x846ca68b) & 0xffffffff
        row ^= row >> 16
        return row % self.set_count

    def access(self, ns, row, insert=True):
        if ns != self.active_namespace:
            if self.active_namespace is not None:
                self.namespace_resets += 1
            self.sets.clear()
            self.active_namespace = ns
        if not self.set_count:
            self.misses += 1
            return False
        key = (*ns, row)
        index = self.set_index(key)
        bucket = self.sets.setdefault(index, [])
        if key in bucket:
            bucket.remove(key)
            bucket.append(key)
            self.hits += 1
            return True
        self.misses += 1
        if insert:
            if len(bucket) == self.ways:
                bucket.pop(0)
                self.evictions += 1
            bucket.append(key)
        return False

    def summary(self):
        slots = self.set_count * self.ways
        return dict(budget_bytes=self.budget, sets=self.set_count, ways=self.ways,
                    slots=slots, payload_bytes=slots * ROW_BYTES,
                    estimated_metadata_bytes=(slots * SLOT_METADATA_BYTES + HEADER_BYTES) if slots else 0,
                    estimated_total_bytes=slots * (ROW_BYTES + SLOT_METADATA_BYTES) + (HEADER_BYTES if slots else 0),
                    hypothetical_hits=self.hits, hypothetical_misses=self.misses,
                    hypothetical_row_reads_avoided=self.hits, hypothetical_raw_bytes_avoided=self.hits * ROW_BYTES,
                    hypothetical_evictions=self.evictions, namespace_resets=self.namespace_resets)


def analyze(paths, budgets, labels=None):
    labels = labels or {}
    caches = [Cache(b * 1024 * 1024) for b in budgets]
    request_unique, read_unique = set(), set()
    groups = collections.OrderedDict()
    totals = collections.Counter()
    spans = []
    excluded = []
    previous_seen = set()
    for path in paths:
        generation = str(path.resolve())
        raw_lines = path.read_text().splitlines()
        events = []
        for lineno, line in enumerate(raw_lines, 1):
            if line.strip():
                try:
                    events.append(json.loads(line))
                except ValueError as error:
                    raise ValueError(f'{path}:{lineno}: {error}') from error
        stages = sorted((e for e in events if e.get('event') == 'stage'), key=lambda e:e['begin_ns'])
        stage_passes = {}
        session = 0
        for stage in stages:
            if stage.get('pos') == 0:
                session += 1
            stage_passes[id(stage)] = 'warm' if session == 1 else ('measured' if session == 2 else f'session-{session}')
        for lineno, line in enumerate(raw_lines, 1):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
                kind = e.get('event', e.get('kind', e.get('type')))
                if kind != 'read':
                    if kind in ('stage', 'background', 'join'):
                        candidates = [s for s in stages if s['begin_ns'] >= e['begin_ns']]
                        target = candidates[0] if candidates else None
                        spans.append(dict(e, generation=generation, inferred_pass=stage_passes.get(id(target), 'unknown')))
                    continue
                if not e.get('ok', True) or e.get('row_failures', 0):
                    # Can't treat failed/invalid rows as successfully cacheable.
                    detail = dict(path=str(path), line=lineno, reason='failed read: excluded cache simulation',
                                  row_calls=e.get('row_calls', 0), pread_calls=e.get('pread_calls', 0),
                                  pread_requested_bytes=e.get('pread_requested_bytes', 0),
                                  pread_returned_bytes=e.get('pread_returned_bytes', 0), errno=e.get('errno'))
                    if e.get('rows_valid'):
                        attempted = read_sequence(e, complete=False)
                        detail['unique_attempted_rows'] = len(set(attempted))
                    excluded.append(detail)
                    continue
                ns = namespace(e, generation)
                seq = read_sequence(e)
                tag = labels.get(str(path), {}).get(str(e.get('id')), {})
                candidates = [s for s in stages if s['begin_ns'] <= e['begin_ns'] <= s['end_ns']]
                if e.get('service') == 'background':
                    candidates = [s for s in stages if s['begin_ns'] >= e['begin_ns']]
                stage = candidates[0] if candidates else None
                inferred_pass = stage_passes.get(id(stage), 'unknown')
                inferred_stage = (f"pos={stage['pos']},count={stage['count']}," +
                    ('background' if e.get('service') == 'background' else 'sync')) if stage else e.get('service', 'unknown')
                group = (path.name, str(tag.get('pass', e.get('pass', inferred_pass))),
                         str(tag.get('corpus', e.get('corpus', path.parent.name))),
                         str(tag.get('stage', e.get('stage', inferred_stage))))
                label = ' / '.join(group)
                g = groups.setdefault(label, dict(source=str(path), pass_name=group[1], stage_label=group[3], requests=0, row_calls=0, pread_calls=0, pread_requested_bytes=0,
                     pread_returned_bytes=0, read_wall_ms=0.0, unique_requests=set(), unique_read_rows=set(),
                     reused_from_previous_reads=0, boundary_duplicate_read_calls=0, page_coverage={str(size):{'distinct_pages':set(),'event_page_fetches':0} for size in (4096,16384)}, simulations=[dict(hits=0, misses=0, evictions=0) for _ in caches]))
                keys = {(ns, row) for row in e['rows']}
                read_keys = {(ns, row) for row in seq}
                g['requests'] += len(e['rows'])
                g['row_calls'] += len(seq)
                g['boundary_duplicate_read_calls'] += len(seq) - len(set(seq))
                for page_size in (4096,16384):
                    pages = set()
                    for row in set(seq):
                        begin = e['table']['offset'] + row * ROW_BYTES
                        pages.update(range(begin//page_size, (begin+ROW_BYTES-1)//page_size+1))
                    page_info = g['page_coverage'][str(page_size)]
                    page_info['distinct_pages'].update((ns,page) for page in pages)
                    page_info['event_page_fetches'] += len(pages)
                g['unique_requests'].update(keys)
                g['unique_read_rows'].update(read_keys)
                g['reused_from_previous_reads'] += sum((ns, row) in previous_seen for row in seq)
                for k in ('pread_calls', 'pread_requested_bytes', 'pread_returned_bytes'):
                    g[k] += e.get(k, 0)
                    totals[k] += e.get(k, 0)
                wall = max(0, e.get('end_ns', 0) - e.get('begin_ns', 0)) / 1e6
                g['read_wall_ms'] += wall
                totals['requests'] += len(e['rows'])
                totals['row_calls'] += len(seq)
                totals['boundary_duplicate_read_calls'] += len(seq) - len(set(seq))
                totals['read_wall_ms'] += wall
                totals[e.get('service', 'unknown') + '_read_wall_ms'] += wall
                request_unique.update(keys)
                read_unique.update(read_keys)
                previous_seen.update(read_keys)
                for i, c in enumerate(caches):
                    evictions_before = c.evictions
                    for row in seq:
                        hit = c.access(ns, row)
                        g['simulations'][i]['hits' if hit else 'misses'] += 1
                    g['simulations'][i]['evictions'] += c.evictions - evictions_before
            except (ValueError, KeyError, TypeError) as error:
                raise ValueError(f'{path}:{lineno}: {error}') from error
    for g in groups.values():
        g['unique_requests'] = len(g['unique_requests'])
        g['unique_read_rows'] = len(g['unique_read_rows'])
        for size, page_info in g['page_coverage'].items():
            page_info['distinct_pages'] = len(page_info['distinct_pages'])
            page_info['hypothetical_page_fetch_bytes'] = page_info['event_page_fetches'] * int(size)
            page_info['byte_amplification_vs_raw_row_calls'] = page_info['hypothetical_page_fetch_bytes'] / max(1,g['row_calls']*ROW_BYTES)
        g['dedup_requests_avoided'] = g['requests'] - g['row_calls']
        for b, simulation in zip(budgets, g['simulations']):
            simulation['budget_mib'] = b
    totals['unique_requested_rows_per_generation'] = len(request_unique)
    totals['unique_actually_read_rows_per_generation'] = len(read_unique)
    totals['unique_requested_rows'] = len({(ns[2],row) for ns,row in request_unique})
    totals['unique_actually_read_rows'] = len({(ns[2],row) for ns,row in read_unique})
    totals['dedup_requests_avoided'] = totals['requests'] - totals['row_calls']
    return dict(schema_version=1, sources=[str(p) for p in paths], totals=dict(totals),
                groups=groups, caches=[c.summary() for c in caches], spans=spans, excluded_reads=excluded,
                limitations=['Global distinct rows use table identity across processes; per-generation distinct counts are also reported. Cache hits never cross process generations.',
                             'Totals and cache simulations include successful read events only; failed attempts are retained separately.',
                             'Cache results are hypothetical reads avoided, not measured speed gains.',
                             'Reader parts run concurrently; simulation concatenates sorted parts by index, not observed inter-thread order.',
                             'Metadata is an explicit C-layout estimate, not measured allocation or contention.',
                             'Namespaces reset on process/model/table replacement; cache is not process-global.',
                             'Without explicit model_generation, same-file same-pointer same-table ABA reuse is excluded by the single-engine harness lifetime contract, not detectable from rows alone.',
                             'Zero-generation runs provide no ordinary decode or MTP coverage.',
                             'Warm/measured labels infer first/second pos=0 sessions unless explicit read-id labels supplied.',
                             'Page coverage models one fetch per touched page per successful read event; cross-partition/sub-batch coalescing is optimistic, not a measured I/O policy.',
                             'Raw row reads/pread calls are not physical SSD reads; process disk accounting is process-wide, includes other I/O and page granularity, and overlapping intervals must not be summed.',
                             'Mapped weights were warmed; PLE reads use the existing F_NOCACHE path. No system cache clearing was performed; no controlled cold SSD versus warm filesystem-cache claim.'])


def bounds(report, wall_ms):
    exposed = report['totals'].get('stage_sync_read_wall_ms', 0)
    # stage_sync contains synchronous PLE reads only; background read service is excluded.
    exposed += sum(max(0, s.get('end_ns', 0)-s.get('begin_ns', 0))/1e6 for s in report['spans']
                   if s.get('event', s.get('kind')) == 'join')
    if wall_ms <= 0 or exposed >= wall_ms:
        raise ValueError('wall_ms must exceed measured exposed PLE span total')
    f = exposed / wall_ms
    return dict(wall_ms=wall_ms, exposed_ple_ms=exposed, exposed_fraction=f,
                eliminate_all_exposed_work_gain_upper_bound_pct=100 * (1/(1-f)-1),
                warning='Ideal optimistic upper bound: assumes all synchronous read work, including sorting/conversion, vanishes; no cache lookup/locking/copy/pressure cost. Hit fraction does not identify exposed latency.',
                hit_proportional_sensitivity=[dict(budget_bytes=c['budget_bytes'],
                    assumed_wait_removed_fraction=(c['hypothetical_hits'] / max(1, c['hypothetical_hits']+c['hypothetical_misses'])),
                    illustrative_gain_pct=100*(1/(1-f*c['hypothetical_hits']/max(1,c['hypothetical_hits']+c['hypothetical_misses']))-1))
                    for c in report['caches']])


def workload_bounds(report, wall_times):
    result = []
    for path, passes in wall_times.items():
        generation = str(Path(path).resolve())
        for pass_name, wall in passes.items():
            selected = {k:v for k,v in report['groups'].items() if Path(v['source']).resolve() == Path(path).resolve() and v['pass_name'] == pass_name}
            sync_ms = sum(g['read_wall_ms'] for k,g in selected.items() if k.endswith('sync'))
            spans = [s for s in report['spans'] if s['generation'] == generation and s['inferred_pass'] == pass_name]
            hit_counts = [dict(c, hypothetical_hits=sum(g['simulations'][i]['hits'] for g in selected.values()),
                             hypothetical_misses=sum(g['simulations'][i]['misses'] for g in selected.values()))
                          for i,c in enumerate(report['caches'])]
            if not selected:
                raise ValueError(f'no traced reads for wall-time workload {path}/{pass_name}')
            subset = dict(totals={'stage_sync_read_wall_ms':sync_ms}, spans=spans, caches=hit_counts)
            result.append(dict(trace=path, pass_name=pass_name, **bounds(subset,float(wall))))
    return result


def stage_bounds(report, wall_times):
    result=[]
    for path, passes in wall_times.items():
        for pass_name, workloads in passes.items():
            for workload, wall in workloads.items():
                is_append = workload == 'append'
                selected = {k:g for k,g in report['groups'].items() if Path(g['source']).resolve()==Path(path).resolve()
                            and g['pass_name']==pass_name and ('count=512,' in g['stage_label']) == is_append}
                sync_ms=sum(g['read_wall_ms'] for g in selected.values() if g['stage_label'].endswith('sync'))
                selected_spans=[s for s in report['spans'] if s['generation']==str(Path(path).resolve())
                                and s['inferred_pass']==pass_name and (s.get('count')==512)==is_append]
                caches=[dict(c,hypothetical_hits=sum(g['simulations'][i]['hits'] for g in selected.values()),
                               hypothetical_misses=sum(g['simulations'][i]['misses'] for g in selected.values()))
                        for i,c in enumerate(report['caches'])]
                if not selected: raise ValueError(f'no reads for {path}/{pass_name}/{workload}')
                result.append(dict(trace=path,pass_name=pass_name,workload=workload,
                                   **bounds(dict(totals={'stage_sync_read_wall_ms':sync_ms},spans=selected_spans,caches=caches),float(wall))))
    return result


def markdown(r):
    t = r['totals']
    lines = ['# Offline E4 row attribution', '',
             f"Requests: {t['requests']:,}; baseline row calls: {t['row_calls']:,}; boundary duplicate row calls: {t['boundary_duplicate_read_calls']:,}; distinct requested rows: {t['unique_requested_rows']:,}; distinct actually read rows: {t['unique_actually_read_rows']:,}.", '',
             '| Budget MiB | Estimated total MiB | Slots | Hypothetical hits / reads avoided | Misses | Evictions |',
             '| --- | --- | --- | --- | --- | --- |']
    for c in r['caches']:
        lines.append(f"| {c['budget_bytes']/2**20:g} | {c['estimated_total_bytes']/2**20:.4f} | {c['slots']:,} | {c['hypothetical_hits']:,} | {c['hypothetical_misses']:,} | {c['hypothetical_evictions']:,} |")
    lines += ['', '| Trace / pass / corpus / stage | Requests | Unique requested | Baseline row calls | Unique read | Reused from earlier read events | Read service ms |', '| --- | --- | --- | --- | --- | --- | --- |']
    for label,g in r['groups'].items():
        lines.append(f"| {label} | {g['requests']:,} | {g['unique_requests']:,} | {g['row_calls']:,} | {g['unique_read_rows']:,} | {g['reused_from_previous_reads']:,} | {g['read_wall_ms']:.3f} |")
    if 'amdahl' in r:
        a = r['amdahl']
        lines += ['', f"Measured exposed synchronous PLE plus join: {a['exposed_ple_ms']:.3f} ms of supplied {a['wall_ms']:.3f} ms. Ideal eliminate-all upper bound: {a['eliminate_all_exposed_work_gain_upper_bound_pct']:.3f}%.", '', a['warning']]
    for a in r.get('workload_amdahl', []) + r.get('stage_amdahl', []):
        lines += ['', f"{a['trace']} / {a['pass_name']} / {a.get('workload','whole pass')}: exposed synchronous PLE + joins {a['exposed_ple_ms']:.3f} ms / {a['wall_ms']:.3f} ms; ideal eliminate-all upper bound {a['eliminate_all_exposed_work_gain_upper_bound_pct']:.3f}%."]
    lines += ['', '| Trace / pass / corpus / stage | 4 KiB touched pages | 4 KiB byte amplification | 16 KiB touched pages | 16 KiB byte amplification |', '| --- | --- | --- | --- | --- |']
    for label,g in r['groups'].items():
        p4,p16=g['page_coverage']['4096'],g['page_coverage']['16384']
        lines.append(f"| {label} | {p4['distinct_pages']:,} | {p4['byte_amplification_vs_raw_row_calls']:.3f}× | {p16['distinct_pages']:,} | {p16['byte_amplification_vs_raw_row_calls']:.3f}× |")
    lines += ['', '| Trace / pass | Interval | Pos / count | Wall ms | Process-wide disk-read bytes delta |', '| --- | --- | --- | --- | --- |']
    for span in r['spans']:
        begin,end=span.get('process_diskio_bytesread_begin',-1),span.get('process_diskio_bytesread_end',-1)
        delta=end-begin if begin>=0 and end>=begin else 'unavailable'
        wall=(span.get('end_ns',0)-span.get('begin_ns',0))/1e6
        lines.append(f"| {Path(span['generation']).parent.name} / {span.get('inferred_pass','unknown')} | {span['event']} | {span.get('pos')} / {span.get('count')} | {wall:.3f} | {delta} |")
    lines += ['', 'Simulation policy: 4-way deterministic hashed LRU, 320-byte original BF16 payload, 32 bytes estimated per-slot tags/LRU, 4096-byte header. Namespace uses explicit process generation, model instance and complete table identity; replacement clears the cache.', '']
    lines += ['- '+s for s in r['limitations']]
    if r['excluded_reads']:
        lines += ['', f"Excluded failed read events: {len(r['excluded_reads'])}; inspect JSON before drawing workload conclusions."]
    return '\n'.join(lines)+'\n'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('traces', nargs='+', type=Path)
    p.add_argument('--budgets-mib', nargs='+', type=int, default=[0,64,256,512])
    p.add_argument('--labels', type=Path, help='JSON: trace path -> read id -> {pass,corpus,stage}')
    p.add_argument('--stage-wall-times', type=Path, help='JSON: trace path -> pass -> {fresh:wall_ms,append:wall_ms}')
    p.add_argument('--wall-times', type=Path, help='JSON: trace path -> {warm: wall_ms, measured: wall_ms}, each whole pass including append')
    p.add_argument('--wall-ms', type=float, help='matching diagnostic workload wall time, optional Amdahl bound')
    p.add_argument('--json-out', required=True, type=Path)
    p.add_argument('--markdown-out', required=True, type=Path)
    args = p.parse_args()
    if any(b < 0 for b in args.budgets_mib):
        p.error('budgets must be nonnegative')
    try:
        r = analyze(args.traces,args.budgets_mib,json.loads(args.labels.read_text()) if args.labels else None)
        if args.stage_wall_times:
            r['stage_amdahl'] = stage_bounds(r,json.loads(args.stage_wall_times.read_text()))
        if args.wall_times:
            r['workload_amdahl'] = workload_bounds(r,json.loads(args.wall_times.read_text()))
        if args.wall_ms is not None:
            r['amdahl'] = bounds(r,args.wall_ms)
    except (OSError,ValueError) as error:
        p.error(str(error))
    args.json_out.write_text(json.dumps(r,indent=2)+'\n')
    args.markdown_out.write_text(markdown(r))


if __name__ == '__main__':
    main()
