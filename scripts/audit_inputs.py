"""Validate frozen evaluation design and summarize retrieval, without model calls."""
import json
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from memorylab.data import load_data,save_json,select_questions
from memorylab.retrieval import read_manifest
root=Path(__file__).resolve().parents[1]
m=read_manifest(root/'data/processed/final96.json')
a=read_manifest(root/'data/processed/ablation24.json')
old={q['qid'] for p in ['pilot','hkust-pilot','dev'] for q in read_manifest(root/f'results/{p}/manifest.json')['questions']}
assert old.isdisjoint(q['qid'] for q in m['questions'])
assert set(q['qid'] for q in a['questions']).issubset(q['qid'] for q in m['questions'])
dev,devmeta=select_questions(load_data(root/'data/raw/locomo10.json'),'dev',10000)
assert set(devmeta['conversation_ids']).isdisjoint(m['selection']['conversation_ids'])
for q in m['questions']:
    c=q['contexts']
    assert len(c['normal'])==5 and len(c['k3'])==3 and len(c['k10'])==10
    assert c['k3']==c['normal'][:3] and c['k10'][:5]==c['normal']
    assert not set(q['evidence']) & {d for chunk in c['evidence_removed'] for d in chunk['dia_ids']}
    assert c['noise2'][:5]==c['normal'] and c['noise5'][:7]==c['noise2'] and c['noise10'][:10]==c['noise5']
    for condition in ['noise2','noise5','noise10']:
        assert q['retrieval_recall'][condition]==q['retrieval_recall']['normal']
summary={'n_questions':len(m['questions']),'n_ablations':len(a['questions']),
         'category_counts':dict(Counter(q['category'] for q in m['questions'])),
         'conversation_counts':dict(Counter(q['sample_id'] for q in m['questions'])),
         'no_previous_question_overlap':True,'no_development_conversation_overlap':True,
         'retrieval':[{'condition':c,'mean_annotated_evidence_recall':sum(q['retrieval_recall'][c] for q in m['questions'])/len(m['questions']),
                       'all_evidence_present':sum(q['retrieval_recall'][c]==1 for q in m['questions'])}
                      for c in m['questions'][0]['contexts']],
         'warning':'Retrieval ID recall is not a semantic sufficiency label; ablations share the main questions.'}
save_json(root/'data/processed/input-audit.json',summary)
print(json.dumps(summary,indent=2))
