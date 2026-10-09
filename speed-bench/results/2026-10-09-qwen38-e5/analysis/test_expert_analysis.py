import unittest
import tempfile
import json
from pathlib import Path
from expert_analysis import effective_count,launch,skew,analyze

class GeometryTests(unittest.TestCase):
    def test_nax_tail_boundaries_and_empty(self):
        counts=[0,32,33,64,65]
        main=dict(path='nax_half',token_tile_width=64,tail_base=64,tiles_per_launch=2,row_blocks=1,grid=[2,5,1])
        tail=dict(path='nax_half',token_tile_width=32,tail_base=64,tiles_per_launch=1,row_blocks=1,grid=[1,5,1])
        self.assertEqual([effective_count(c,main) for c in counts],[0,0,33,64,64])
        self.assertEqual([effective_count(c,tail) for c in counts],[0,32,0,0,1])
        a,b=launch(counts,main),launch(counts,tail)
        self.assertEqual(a['logical_routes']+b['logical_routes'],sum(counts))
        self.assertEqual(a['active_threadgroups'],3)
        self.assertEqual(a['empty_threadgroups'],7)
        self.assertEqual(b['active_threadgroups'],2)
        self.assertEqual(b['empty_threadgroups'],3)

    def test_simd_tail_widths_and_inherited_stride(self):
        counts=[1,8,9,16,17,32,33,64,65]
        main=dict(path='simdgroup',token_tile_width=64,tail_base=64,tiles_per_launch=8,row_blocks=1,grid=[8,9,1])
        tails=[dict(main,token_tile_width=w,grid=[1,9,1]) for w in (8,16,32)]
        self.assertEqual([effective_count(c,main) for c in counts],[0,0,0,0,0,0,33,64,64])
        self.assertEqual(sum(launch(counts,d)['logical_routes'] for d in [main]+tails),sum(counts))
        self.assertEqual(launch(counts,tails[0])['launched_stripes'],1)
        self.assertEqual(launch(counts,tails[0])['tiles_per_launch'],8)

    def test_capped_loop_and_conserved_routes(self):
        # T=64, K=10: all counts<=T and conserved route total640.
        counts=[64]*10+[0]*6
        self.assertEqual(sum(counts),64*10)
        d=dict(path='simdgroup',token_tile_width=8,tail_base=0,tiles_per_launch=2,row_blocks=2,grid=[4,16,1])
        a=launch(counts,d)
        self.assertEqual(a['logical_routes'],640)
        self.assertEqual(a['max_stripe_loop_iterations'],4)
        self.assertEqual(a['experts_with_multiple_stripe_iterations'],10)
        self.assertEqual(a['route_share_in_experts_exceeding_stripe_capacity'],1)
        self.assertEqual(a['active_threadgroups'],40)
        self.assertEqual(a['empty_threadgroups'],24)
        self.assertEqual(skew(counts)['active_count_median'],64)

    def test_flat_dispatch_schema_measured_only(self):
        counts=[128]*10+[0]*6
        desc=dict(path='nax_half',token_tile_width=64,tail_base=0,tiles_per_launch=2,
                  row_tile_width=64,out_rows=64,grid=[2,16,1],expert_major=1,weight_type=12,ok=True)
        event=dict(event='moe_counts',phase='measured',layer=0,pos=0,T=128,n_slots=10,n_expert=16,list_cap=128,
                   counts=counts,sum_counts=1280,valid=True,profile_enabled=True,profile_ms={'mid':1,'down':2},
                   dispatches=[dict(desc,phase=stage) for stage in ('mid','down')])
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'counts.jsonl'
            path.write_text(json.dumps(dict(event,phase='warm'))+'\n'+json.dumps(event)+'\n')
            result=analyze([path])
        self.assertEqual(len(result['records']),1)
        self.assertEqual(result['groups'][0]['pass_name'],'measured')
        self.assertEqual(result['groups'][0]['dispatch_totals']['mid']['active_threadgroups'],20)

if __name__=='__main__':unittest.main()
