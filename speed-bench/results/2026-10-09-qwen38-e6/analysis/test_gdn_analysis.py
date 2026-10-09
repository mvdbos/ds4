#!/usr/bin/env python3
"""Tiny pure-data validation gates; no files/models/GPU."""
import copy,unittest
from gdn_analysis import STAGES,LAYERS,chunks,validate_records
def fixture():
    rows=[]
    for seq,(pos,T,l) in enumerate(((p,T,l) for p,T in chunks(16384) for l in LAYERS),1):
        rows.append(dict(schema=1,event='gdn_profile',phase='measured',sequence=seq,ok=True,valid=True,pos=pos,T=T,layer=l,Hk=16,Hv=48,D=128,
            model_instance='m',graph_instance='g',projection_types=[8,8,0,0,8],prior_wait_ms=1,stages_ms={k:1 for k in STAGES},
            scan_dispatch=dict(ok=True,kernel='kernel_qwen4_gdn_scan_r4',n_tokens=T,n_k_head=16,n_v_head=48,head_dim=128,snap_tok=2**32-1,snap2_tok=2**32-1,
                               grid=[32,48,1],threadgroup=[32,1,1],dynamic_shared_bytes=0)))
    return rows
class Gates(unittest.TestCase):
    def test_complete(self):self.assertEqual(len(validate_records(fixture(),16384)),5)
    def test_missing_or_warm(self):
        r=fixture()
        with self.assertRaises(ValueError):validate_records(r[:-1],16384)
        r[0]['phase']='warm'
        with self.assertRaises(ValueError):validate_records(r,16384)
    def test_geometry(self):
        r=fixture();r[0]['scan_dispatch']['threadgroup']=[64,1,1]
        with self.assertRaises(ValueError):validate_records(r,16384)
    def test_bad_timing_or_layer(self):
        r=fixture();r[0]['stages_ms']['scan']=float('nan')
        with self.assertRaises(ValueError):validate_records(r,16384)
        r=fixture();r[0]['layer']=3
        with self.assertRaises(ValueError):validate_records(r,16384)
if __name__=='__main__':unittest.main()
