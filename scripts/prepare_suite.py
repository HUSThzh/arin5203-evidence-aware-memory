"""Freeze deterministic subset manifests and the full run plan; no API calls."""
import json
import random
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from memorylab.data import digest, save_json
from memorylab.retrieval import read_manifest

root = Path(__file__).resolve().parents[1]
main = read_manifest(root/'data/processed/final96.json')
rng = random.Random(520316)
selected = []
for category in [1, 2, 4]:
    bucket = [q for q in main['questions'] if q['category'] == category]
    selected.extend(rng.sample(bucket, 8))
subset = {k:v for k,v in main.items() if k != 'manifest_id'}
subset['questions'] = sorted(selected, key=lambda q:q['qid'])
subset['parent_manifest_id'] = main['manifest_id']
subset['selection'] = {**main['selection'], 'selected':24, 'subset_seed':520316,
                       'purpose':'prespecified category-balanced ablation subset'}
subset['manifest_id'] = digest(subset)
save_json(root/'data/processed/ablation24.json', subset)
plan = {'schema_version':1, 'provider':'deepseek', 'model':'deepseek-flash',
        'max_tokens':768, 'workers':2, 'max_cost_cny':8.5,
        'ledger':'results/final-budget.jsonl',
        'price_date':'2026-11-16', 'input_cny_per_million':2, 'output_cny_per_million':8,
        'runs':[
        {'name':'final-main', 'manifest':'data/processed/final96.json',
         'conditions':['normal','evidence_removed','noisy'], 'methods':['baseline','evidence_aware']},
        {'name':'final-controls','manifest':'data/processed/ablation24.json',
         'conditions':['normal'], 'methods':['baseline','evidence_aware','reminder','gate_only']},
        {'name':'final-retrieval','manifest':'data/processed/ablation24.json',
         'conditions':['k3','k10'], 'methods':['baseline','evidence_aware']},
        {'name':'final-noise','manifest':'data/processed/ablation24.json',
         'conditions':['noise2','noise5','noise10'], 'methods':['baseline','evidence_aware']}],
        'status':'prepared_not_run',
        'note':'8.50 CNY conservative local spend guard; price-based accounting is not provider billing.'}
for run in plan['runs']:
    run['manifest_id'] = read_manifest(root/run['manifest'])['manifest_id']
plan['plan_id']=digest(plan)
save_json(root/'data/processed/final-plan.json',plan)
print(json.dumps({'plan_id':plan['plan_id'],'questions':96,'ablation_questions':24,'planned_outputs':912},indent=2))

review_rng=random.Random(520317)
review_qids=[]
for category in [1,2,4]:
    review_qids.extend(q['qid'] for q in review_rng.sample([q for q in main['questions'] if q['category']==category],4))
save_json(root/'data/processed/review-selection.json',{
    'seed':520317,'manifest_id':main['manifest_id'],'qid_selection_before_outputs':True,
    'qids':sorted(review_qids),'conditions':['normal','evidence_removed','noisy'],
    'methods':['baseline','evidence_aware'],'planned_rows':72,
    'instruction':'Two team members independently annotate, then preserve judgments and adjudicate disagreements. Missing outputs are reported; do not silently replace sampled questions.'})
