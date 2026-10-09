#!/usr/bin/env python3
import hashlib,json,math,struct,sys
from pathlib import Path
r=Path(__file__).resolve().parent
records=[]
for corpus in sys.argv[1:]:
 a=r/('control-'+corpus)/'logits';b=r/('profile-'+corpus)/'logits'
 assert {p.name for p in a.glob('*.json')}=={p.name for p in b.glob('*.json')}
 assert len(list(a.glob('*.json')))==4
 for path in sorted(a.glob('*.json')):
  x=json.loads(path.read_text());y=json.loads((b/path.name).read_text())
  for obj in (x,y):assert all(v is not None and math.isfinite(v) for v in obj['logits'])
  pack=lambda v:struct.pack('<'+'f'*len(v),*v)
  first,second=pack(x['logits']),pack(y['logits']);assert first==second
  assert {k:v for k,v in x.items() if k!='logits'}=={k:v for k,v in y.items() if k!='logits'}
  records.append({'corpus':corpus,'file':path.name,'vocab':len(x['logits']),'bytes':len(first),'sha256_f32':hashlib.sha256(first).hexdigest(),'exact':True})
result={'frontiers':len(records),'bytes':sum(x['bytes'] for x in records),'all_finite_and_exact':True,'records':records}
(r/'observer-correctness.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k!='records'}))
