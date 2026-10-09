import importlib.util,json,pathlib,tempfile,unittest
spec=importlib.util.spec_from_file_location('decode_analysis',pathlib.Path(__file__).with_name('decode_analysis.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class DecodeAnalysisTests(unittest.TestCase):
 def fixture(self,p,mode='mtp',tokens=(1,2,3),temp=0):
  p.mkdir();manifest={'mode':mode,'prefix':16384,'corpus':'code','gen':128,'sampling':{'temperature':temp},'diagnostic':True,'block':1,'depth_policy':'auto','warm_gen':64,'diagnostic_kind':'trace','fixture_sha256':'fixture','source_sha256':'source','shader_sha256':'shader','binary_sha256':'binary'}
  result={'mode':mode,'prefix':16384,'cycles':1,'generated_tokens':len(tokens),'decode_tps':50,'request_generated_tps':3}
  for file,obj in [('command.json',manifest),('measured.result.json',result),('measured.tokens.json',tokens),('exit.json',{'returncode':0})]: (p/file).write_text(json.dumps(obj))
  (p/'measured.cycles.jsonl').write_text(json.dumps({'committed':len(tokens),'eval_ms':10})+'\n')
  return p
 def test_trace_acceptance_and_nested_embedding(self):
  with tempfile.TemporaryDirectory() as d:
   p=self.fixture(pathlib.Path(d)/'run');trace={'phase':'measured','ok':True,'attempted_first':1,'accepted_first':1,'attempted_second':1,'accepted_second':1,'wall_ms':10,'spans_ms':{'verify':5,'draft':3,'chain':1,'restore':0,'replay_check':0.01,'embedding_cpu_upload':0.1}}
   (p/'mtp.jsonl').write_text(json.dumps(trace)+'\n');x=m.load(p)['diagnostic_cycle_stats'];self.assertEqual(x['second_draft_acceptance'],1);self.assertEqual(x['nested_embedding_ms'],0.1);self.assertEqual(x['wall_ms'],10)
 def test_invalid_cycle_conservation(self):
  with tempfile.TemporaryDirectory() as d:
   p=self.fixture(pathlib.Path(d)/'run');(p/'measured.cycles.jsonl').write_text('{"committed":2,"eval_ms":10}\n')
   with self.assertRaisesRegex(ValueError,'conservation'):m.load(p)
 def test_auto_depth_second_conditional_excludes_shallow_accepts(self):
  with tempfile.TemporaryDirectory() as d:
   p=self.fixture(pathlib.Path(d)/'run');r=json.loads((p/'measured.result.json').read_text());r['cycles']=3;(p/'measured.result.json').write_text(json.dumps(r));(p/'measured.cycles.jsonl').write_text((''+json.dumps({'committed':1,'eval_ms':10})+'\n')*3)
   trace={'phase':'measured','ok':True,'attempted_first':1,'accepted_first':1,'attempted_second':0,'accepted_second':0,'wall_ms':10,'spans_ms':{'verify':5,'draft':3,'chain':1,'restore':0,'replay_check':0,'embedding_cpu_upload':0.1}}
   deep=dict(trace,attempted_second=1,accepted_second=1);rejected=dict(trace,attempted_second=1,accepted_first=0)
   (p/'mtp.jsonl').write_text('\n'.join(json.dumps(q) for q in [trace,deep,rejected])+'\n');s=m.load(p)['diagnostic_cycle_stats'];self.assertEqual(s['second_draft_acceptance'],0.5);self.assertEqual(s['first_draft_accepted_in_second_proposal_cycles'],1);self.assertEqual(s['second_acceptance_conditional_on_first'],1)
 def test_greedy_mismatch_classified_separately(self):
  with tempfile.TemporaryDirectory() as d:
   a=self.fixture(pathlib.Path(d)/'plain','plain',(1,2,3));b=self.fixture(pathlib.Path(d)/'mtp','mtp',(1,4,3));q=m.analyze([a,b])['within_block_comparisons'][0];self.assertEqual(q['first_pair_first_mismatch'],1);self.assertIn('correctness',q['interpretation'])
 def test_protocols_not_pooled(self):
  with tempfile.TemporaryDirectory() as d:
   a=self.fixture(pathlib.Path(d)/'plain','plain');b=self.fixture(pathlib.Path(d)/'mtp');manifest=json.loads((b/'command.json').read_text());manifest['warm_gen']=32;(b/'command.json').write_text(json.dumps(manifest));self.assertEqual(m.analyze([a,b])['within_block_comparisons'],[])
 def test_same_arm_mixed_binary_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   a=self.fixture(pathlib.Path(d)/'plain','plain');b=self.fixture(pathlib.Path(d)/'mtp');c=self.fixture(pathlib.Path(d)/'mtp2');manifest=json.loads((c/'command.json').read_text());manifest['binary_sha256']='other';(c/'command.json').write_text(json.dumps(manifest))
   with self.assertRaisesRegex(ValueError,'Mixed build'):m.analyze([a,b,c])
 def test_sampled_divergence_not_exactness_failure(self):
  with tempfile.TemporaryDirectory() as d:
   a=self.fixture(pathlib.Path(d)/'plain','plain',(1,2,3),1);b=self.fixture(pathlib.Path(d)/'mtp','mtp',(1,4,3),1);q=m.analyze([a,b])['within_block_comparisons'][0];self.assertIn('need not equal',q['interpretation'])
if __name__=='__main__':unittest.main()
