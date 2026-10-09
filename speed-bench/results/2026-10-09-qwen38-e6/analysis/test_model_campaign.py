"""Tiny offline guard tests; no real evidence files or inference actions."""
import copy
import unittest
from unittest.mock import patch
import model_campaign as subject

def row(nsg, seconds):
    return dict(path='mock', manifest=dict(binary_sha256='binary', shader_sha256='shader', fixture_sha256='corpus'),
                nsg=nsg, start=16384, keys=[(16384,16384),(16896,512),(18944,2048),(27136,8192)],
                prefill_seconds=[seconds]*4,total_prefill_seconds=seconds*4,
                frontiers={'mock':({'vocab':1},b'\x00\x00\x80\x3f')},
                normalized_env={'schedule':'same'},normalized_argv=['same-binary','same-input'])

class CampaignGuards(unittest.TestCase):
    def evaluate(self, rows):
        with patch.object(subject,'load_run',side_effect=rows):
            return subject.analyze([('mock-block',['0','1','2','3'])])
    def test_duration_ratio(self):
        r=self.evaluate([row(1,4),row(2,2),row(2,2),row(1,4)])
        self.assertAlmostEqual(r['total_geometric_mean_throughput_change_percent'],100)
        self.assertTrue(r['all_finite_and_exact'])
        self.assertFalse(r['decode_tested'])
    def test_wrong_order_rejected(self):
        with self.assertRaisesRegex(ValueError,'ABBA or BAAB'):
            self.evaluate([row(1,4),row(2,2),row(1,4),row(2,2)])
    def test_binary_mix_rejected(self):
        rows=[row(1,4),row(2,2),row(2,2),row(1,4)]
        rows[1]['manifest']['binary_sha256']='other'
        with self.assertRaisesRegex(ValueError,'source/input/arguments'):
            self.evaluate(rows)
    def test_one_float_bit_mismatch_rejected(self):
        rows=[row(1,4),row(2,2),row(2,2),row(1,4)]
        rows[2]['frontiers']=copy.deepcopy(rows[2]['frontiers'])
        rows[2]['frontiers']['mock']=({'vocab':1},b'\x01\x00\x80\x3f')
        with self.assertRaisesRegex(ValueError,'float32/metadata mismatch'):
            self.evaluate(rows)
    def test_metadata_mismatch_rejected(self):
        rows=[row(1,4),row(2,2),row(2,2),row(1,4)]
        rows[2]['frontiers']={'mock':({'vocab':2},b'\x00\x00\x80\x3f')}
        with self.assertRaisesRegex(ValueError,'float32/metadata mismatch'):
            self.evaluate(rows)

if __name__=='__main__':unittest.main()
