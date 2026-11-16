"""Offline prospective estimate; no credentials or API calls needed."""
import json
import math
import statistics
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from memorylab import prompts
from memorylab.data import save_json
from memorylab.experiment import latest_records
from memorylab.retrieval import read_manifest

root = Path(__file__).resolve().parents[1]
plan = json.loads((root/'data/processed/final-plan.json').read_text())
historical = latest_records(root/'results/pilot/predictions.jsonl')
outputs, checks, ratios = [], [], []
hist_manifest = read_manifest(root/'results/pilot/manifest.json')
questions = {q['qid']:q for q in hist_manifest['questions']}
for r in historical.values():
    if r['status'] != 'ok': continue
    if r.get('check') is not None: checks.append(r['check']['sufficient'])
    q = questions[r['qid']]
    for i, c in enumerate(r['calls']):
        kind = 'check' if r['method']=='evidence_aware' and i==0 else 'answer'
        system = prompts.CHECK if kind=='check' else prompts.ANSWER
        user = prompts.user_content(q['question'], q['contexts'][r['condition']])
        if kind=='answer' and r.get('check'):
            user += '\nEvidence assessment (verify against memories): ' + json.dumps(r['check'])
        usage = c['attempts'][-1]['usage']
        if usage.get('prompt_tokens'): ratios.append(usage['prompt_tokens']/(len(system)+len(user)))
        if usage.get('completion_tokens') is not None: outputs.append(usage['completion_tokens'])
pass_rate = sum(checks)/len(checks) if checks else .5
# Use at least official 0.3 token/English character and a 20% calibration margin.
ratio = max(.3, statistics.mean(ratios)*1.2) if ratios else .3
completion = statistics.mean(outputs) if outputs else 100
rows = []
for run in plan['runs']:
    manifest=read_manifest(root/run['manifest'])
    expected_input = expected_output = max_input = max_output = calls = max_calls = 0
    for q in manifest['questions']:
        for condition in run['conditions']:
            user = prompts.user_content(q['question'],q['contexts'][condition])
            for method in run['methods']:
                stages = [(prompts.ANSWER, 1, 0)]
                if method=='reminder': stages=[(prompts.REMINDER,1,0)]
                if method in ['evidence_aware','gate_only']:
                    stages=[(prompts.CHECK,1,0),(prompts.ANSWER,pass_rate,800 if method=='evidence_aware' else 0)]
                for system, probability, assessment_chars in stages:
                    tokens=(len(system)+len(user)+assessment_chars)*ratio+32
                    expected_input += tokens*probability
                    expected_output += completion*probability
                    calls += probability
                    max_input += tokens + (max(0, plan['max_tokens'] - assessment_chars*ratio) if assessment_chars else 0)
                    max_output += plan['max_tokens']
                    max_calls += 1
    price=lambda i,o:(i*plan['input_cny_per_million']+o*plan['output_cny_per_million'])/1e6
    expected=price(expected_input,expected_output)
    ceiling=price(max_input,max_output)
    rows.append({'run':run['name'],'planned_outputs':len(manifest['questions'])*len(run['conditions'])*len(run['methods']),
                 'expected_calls':round(calls), 'all_checks_pass_calls':max_calls,
                 'estimated_input_tokens':round(expected_input), 'estimated_output_tokens':round(expected_output),
                 'peak_expected_cny':round(expected,3),'peak_expected_plus_25pct_cny':round(expected*1.25,3),
                 'peak_all_checks_pass_max_output_cny':round(ceiling,3)})
report={'price_source':'https://api-docs.deepseek.com/zh-cn/quick_start/pricing/',
        'token_estimate_source':'https://api-docs.deepseek.com/quick_start/token_usage/',
        'price_date':'2026-11-16','plan_id':plan['plan_id'],
        'calibration':{'source':'results/pilot (historical direct-provider run)', 'stage_samples':len(outputs),
            'mean_output_tokens':round(completion,2),'observed_check_pass_rate':round(pass_rate,3),
            'mean_prompt_tokens_per_character':round(statistics.mean(ratios),3),
            'estimated_prompt_tokens_per_character':round(ratio,3)},
        'rows':rows,
        'totals':{k:round(sum(row[k] for row in rows),3) for k in rows[0] if k!='run'},
        'limitations':['Prospective estimate, not a guarantee; API generation was not invoked.',
                       'Full input price and no local cache reuse assumed, including repeated controls.',
                       'All-checks-pass/max-output case is a stress estimate, not a hard tokenization bound.',
                       'Three-attempt stress case costs up to three times the single-attempt stress estimate.',
                       'No paid external judge is included; independent human review is manual.',
                       'Off-peak token rates halve these price estimates; no scheduling is automatic.']}
save_json(root/'data/processed/cost-estimate.json',report)
print(json.dumps(report,ensure_ascii=False,indent=2))
