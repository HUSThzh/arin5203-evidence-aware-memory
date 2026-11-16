"""Export fixed selected outputs under opaque IDs without exposing method/check."""
import hashlib,json,random
from pathlib import Path
root=Path(__file__).resolve().parents[2]
out=Path(__file__).parent
selection=json.loads((root/'data/processed/review-selection.json').read_text())
manifest=json.loads((root/'results/final-main/manifest.json').read_text())
lookup={q['qid']:q for q in manifest['questions']}
records={}
for line in (root/'results/final-main/predictions.jsonl').read_text().splitlines():
 r=json.loads(line); records[(r['qid'],r['condition'],r['method'])]=r
mapping=[]; blind=[]; missing=[]
for qid in selection['qids']:
 for condition in selection['conditions']:
  q=lookup[qid]
  for method in selection['methods']:
   record=records.get((qid,condition,method))
   if not record or record['status']!='ok':
    missing.append((qid,condition,method));continue
   code=hashlib.sha256(f'520317:{qid}:{condition}:{method}'.encode()).hexdigest()[:12]
   mapping.append({'audit_id':code,'qid':qid,'condition':condition,'method':method})
   blind.append({'audit_id':code,'qid':qid,'condition':condition,'question':q['question'],
      'answer':record['output']['answer'],'abstain':record['output']['abstain'],
      'citations':record['output']['citations']})
random.Random(520318).shuffle(blind)
(out/'blind_outputs.json').write_text(json.dumps(blind,ensure_ascii=False,indent=2)+'\n')
(out/'blind_mapping.json').write_text(json.dumps(mapping,indent=2)+'\n')
print(json.dumps({'available':len(blind),'missing':len(missing),'missing_qids':sorted(set(m[0] for m in missing))}))
