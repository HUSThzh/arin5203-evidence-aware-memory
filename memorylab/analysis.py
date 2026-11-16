"""Paired descriptive analysis with conversation-cluster bootstrap intervals."""
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

from .data import save_json
from .evaluation import mean, scores, write_csv
from .experiment import latest_records
from .retrieval import read_manifest


def paired_interval(items, repetitions=2000, seed=5203):
    """Resample whole conversations; retain paired observations within each cluster.

    Each item is (conversation_id, within-question method-minus-baseline delta).
    The point estimate weights questions equally; bootstrap ratios permit varying
    cluster sizes. Few conversations make these intervals unstable.
    """
    if repetitions < 1:
        raise ValueError('repetitions must be positive')
    groups = defaultdict(list)
    for cluster, value in items:
        groups[cluster].append(value)
    point = mean([v for _, v in items])
    if len(groups) < 2:
        return {'difference': point, 'ci_low': None, 'ci_high': None, 'n_clusters': len(groups)}
    rng, keys = random.Random(seed), sorted(groups)
    values = sorted(mean([x for key in rng.choices(keys, k=len(keys)) for x in groups[key]])
                    for _ in range(repetitions))
    def quantile(p):
        location = (len(values) - 1) * p
        lower = int(location)
        return values[lower] + (values[min(lower + 1, len(values) - 1)] - values[lower]) * (location - lower)
    return {'difference': point, 'ci_low': quantile(.025), 'ci_high': quantile(.975), 'n_clusters': len(keys)}


def analyze(run_dir, repetitions=2000):
    root = Path(run_dir)
    manifest = read_manifest(root / 'manifest.json')
    config = json.loads((root / 'run.json').read_text())['config']
    methods = config.get('methods', ['baseline', 'evidence_aware'])
    records = latest_records(root / 'predictions.jsonl')
    contrasts, summary, review = [], [], []
    for condition in config['conditions']:
        for method in methods:
            successes = [(q, records[(q['qid'], condition, method)]) for q in manifest['questions']
                         if records.get((q['qid'], condition, method), {}).get('status') == 'ok']
            summary.append({'condition': condition, 'method': method, 'n_expected': len(manifest['questions']),
                            'n_success': len(successes), 'n_missing_or_failed': len(manifest['questions'])-len(successes)})
            for q, rec in successes:
                o = rec['output']
                review.append({'qid': q['qid'], 'condition': condition, 'method': method,
                    'question': q['question'], 'gold_answer': q['answer'], 'answer': o['answer'],
                    'abstain': o['abstain'], 'citations': json.dumps(o['citations']),
                    'context': '\n\n'.join(c['text'] for c in q['contexts'][condition]),
                    'context_sufficient': '', 'answer_supported': '', 'citations_support_answer': '',
                    'reviewer': '', 'notes': ''})
        if 'baseline' not in methods:
            continue
        for method in methods:
            if method == 'baseline':
                continue
            pairs = [q for q in manifest['questions'] if all(records.get((q['qid'], condition, m), {}).get('status') == 'ok'
                     for m in ['baseline', method])]
            for category in [None, 1, 2, 4]:
                subset = [q for q in pairs if category is None or q['category'] == category]
                for metric in ['em', 'custom_token_f1', 'coverage']:
                    values = []
                    baseline, treatment = [], []
                    for q in subset:
                        row = []
                        for m in ['baseline', method]:
                            o = records[(q['qid'], condition, m)]['output']
                            em, f1 = scores(o['answer'], q['answer'])
                            row.append({'em': em, 'custom_token_f1': f1, 'coverage': float(not o['abstain'])}[metric])
                        baseline.append(row[0]); treatment.append(row[1])
                        values.append((q['sample_id'], row[1]-row[0]))
                    contrasts.append({'condition': condition, 'method': method, 'category': category or 'all',
                        'metric': metric, 'n_paired': len(subset), 'baseline_mean': mean(baseline),
                        'method_mean': mean(treatment), **paired_interval(values, repetitions)})
    save_json(root / 'analysis.json', {'contrasts': contrasts, 'completion': summary,
        'interval': '95% percentile conversation-cluster bootstrap, seed=5203; descriptive, unadjusted for multiplicity',
        'limitations': ['Question holdout may share conversations with exploratory pilot',
                       'At most eight evaluation conversation clusters; intervals are unstable',
                       'Independent human evidence support labels remain required for hallucination claims']})
    write_csv(root / 'contrasts.csv', contrasts)
    write_csv(root / 'completion.csv', summary)
    merge_review(root / 'review.csv', review)
    return contrasts


def merge_review(path, fresh):
    """Append newly available outputs after retries without deleting reviewer work."""
    old = []
    if Path(path).exists():
        with Path(path).open(encoding='utf-8-sig', newline='') as handle:
            old = list(csv.DictReader(handle))
    key = lambda r: (r['qid'], r['condition'], r['method'])
    indexed = {key(r): r for r in old}
    changed = False
    for row in fresh:
        if key(row) not in indexed:
            indexed[key(row)] = row
            changed = True
    if changed:
        write_csv(path, list(indexed.values()))
