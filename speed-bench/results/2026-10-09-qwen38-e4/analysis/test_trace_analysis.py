import json
import tempfile
import unittest
from pathlib import Path
from trace_analysis import Cache, HEADER_BYTES, SLOT_METADATA_BYTES, ROW_BYTES, namespace, read_sequence, analyze, bounds, workload_bounds, stage_bounds

TABLE = dict(stat_valid=1,dev=1,ino=2,file_size=100000,mtime_ns=4,offset=5,rows=10000,width=160,type=30)


def event(rows, parts=None):
    return dict(event='read', id=1, service='stage_sync', rows=rows,count=len(rows), rows_valid=1,
                partitions=parts or [],table=TABLE,model_instance='0x123',ok=1,begin_ns=1,end_ns=1000001)


class TraceTests(unittest.TestCase):
    def test_dedup_boundary(self):
        e=event([7,3,7,7,3,8], [dict(off=0,begin=0,end=3,row_calls=2),dict(off=0,begin=3,end=6,row_calls=2)])
        e['row_calls']=4
        self.assertEqual(read_sequence(e),[3,7,7,8])
        self.assertEqual(len(set(e['rows'])),3)

    def test_batch_boundary(self):
        e=event([9]*4097,[dict(off=0,begin=0,end=4096,row_calls=1),dict(off=4096,begin=0,end=1,row_calls=1)])
        self.assertEqual(read_sequence(e),[9,9])

    def test_failed_prefix(self):
        e=event([2,1,1,3],[dict(off=0,begin=0,end=4,row_calls=2)])
        self.assertEqual(read_sequence(e),[1,2])

    def test_invalid_coverage(self):
        e=event([2,1,3],[dict(off=0,begin=1,end=3,row_calls=2)])
        with self.assertRaises(ValueError): read_sequence(e)

    def test_collision_eviction_lru(self):
        c=Cache(HEADER_BYTES+4*(ROW_BYTES+SLOT_METADATA_BYTES))
        ns=namespace(event([1]),'run1')
        for row in [1,2,3,4]: self.assertFalse(c.access(ns,row))
        self.assertTrue(c.access(ns,1))
        self.assertFalse(c.access(ns,5))
        self.assertFalse(c.access(ns,2))
        self.assertTrue(c.access(ns,1))
        self.assertEqual(c.evictions,2)

    def test_context_switch_table_generation(self):
        c=Cache(HEADER_BYTES+4*(ROW_BYTES+SLOT_METADATA_BYTES))
        ns=namespace(event([1]),'run1')
        self.assertFalse(c.access(ns,1))
        self.assertTrue(c.access(ns,1))  # session switch, same engine/table retained
        e=event([1]); e['table']=dict(TABLE,offset=6)
        self.assertFalse(c.access(namespace(e,'run1'),1))
        self.assertFalse(c.access(ns,1))  # replacement invalidates old table
        self.assertFalse(c.access(namespace(event([1]),'run2'),1))

    def test_zero_and_budget(self):
        c=Cache(64*2**20)
        self.assertLessEqual(c.summary()['estimated_total_bytes'],64*2**20)
        self.assertFalse(Cache(0).access(('gen','model','table'),1))

    def test_report_and_exposed_bound(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'trace.jsonl'
            e=event([1,2,1]); e['row_calls']=3
            p.write_text('\n'.join(json.dumps(x) for x in [e,dict(event='background',begin_ns=1,end_ns=1000000000),dict(event='join',begin_ns=2,end_ns=1000002),dict(event='read',**{k:v for k,v in dict(e,id=2).items() if k!='event'})]))
            r=analyze([p],[0,64])
            self.assertEqual(r['totals']['requests'],6)
            self.assertEqual(r['totals']['unique_requested_rows'],2)
            self.assertEqual(r['caches'][1]['hypothetical_hits'],4)
            a=bounds(r,100)
            self.assertEqual(a['exposed_ple_ms'],3)
            self.assertLess(a['eliminate_all_exposed_work_gain_upper_bound_pct'],4)

    def test_warm_to_measured_and_separate_processes(self):
        with tempfile.TemporaryDirectory() as directory:
            paths=[]
            for name in ['code','text']:
                folder=Path(directory)/name; folder.mkdir()
                p=folder/'trace.jsonl'; paths.append(p)
                events=[]
                for i in range(2):
                    e=event([5,6]); e.update(id=i+1,begin_ns=i*10000000+1000,end_ns=i*10000000+1001000)
                    events.extend([e,dict(event='stage',pos=0,count=2,begin_ns=i*10000000,end_ns=i*10000000+2000000)])
                p.write_text('\n'.join(json.dumps(e) for e in events))
            r=analyze(paths,[0,64])
            self.assertEqual(r['caches'][1]['hypothetical_hits'],4)
            self.assertEqual(r['caches'][1]['hypothetical_misses'],4)
            a=workload_bounds(r,{str(paths[0]):{'measured':100}})
            self.assertEqual(a[0]['exposed_ple_ms'],1)
            self.assertEqual(a[0]['hit_proportional_sensitivity'][1]['assumed_wait_removed_fraction'],1)
            self.assertEqual({s['inferred_pass'] for s in r['spans']},{'warm','measured'})

    def test_page_crossing_and_stage_denominator(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'trace.jsonl'
            e=event([12]); e.update(begin_ns=1000,end_ns=1001000)
            p.write_text('\n'.join(json.dumps(x) for x in [e,dict(event='stage',pos=0,count=8192,begin_ns=0,end_ns=2000000)]))
            r=analyze([p],[0,64])
            g=next(iter(r['groups'].values()))
            self.assertEqual(g['page_coverage']['4096']['distinct_pages'],2)
            self.assertEqual(g['page_coverage']['16384']['distinct_pages'],1)
            a=stage_bounds(r,{str(p):{'warm':{'fresh':100}}})
            self.assertEqual(a[0]['exposed_ple_ms'],1)
            self.assertEqual(a[0]['workload'],'fresh')


if __name__=='__main__': unittest.main()
