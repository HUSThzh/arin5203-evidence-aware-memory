"""Run the frozen suite only with --execute. Defaults to a free local plan check."""
import argparse
import fcntl
import json
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from memorylab.analysis import analyze
from memorylab.data import digest, save_json
from memorylab.evaluation import evaluate
from memorylab.experiment import run
from memorylab.retrieval import read_manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true',help='Send paid requests using the frozen 8.50 CNY local guard')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    os.chdir(root)
    plan=json.loads(Path('data/processed/final-plan.json').read_text())
    if digest({k:v for k,v in plan.items() if k!='plan_id'})!=plan['plan_id']:
        raise SystemExit('Plan checksum mismatch; do not silently edit a frozen run')
    manifests={}
    for spec in plan['runs']:
        manifest=read_manifest(spec['manifest'])
        if manifest['manifest_id']!=spec['manifest_id']:
            raise SystemExit('Manifest no longer matches frozen plan')
        if any(c not in q['contexts'] for q in manifest['questions'] for c in spec['conditions']):
            raise SystemExit('Condition missing from manifest')
        manifests[spec['name']]=manifest
    print(f"Validated {len(plan['runs'])} runs; local spend guard = CNY {plan['max_cost_cny']:.2f}")
    if not args.execute:
        print('No API calls made. Use --execute only when ready to spend API balance.')
        return
    lock_path=Path(plan['ledger']).with_suffix('.lock')
    lock_path.parent.mkdir(exist_ok=True,parents=True)
    with lock_path.open('w') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Another final-suite runner holds the shared budget lock')
        for spec in plan['runs']:
            out=Path('results')/spec['name']
            records=run(manifests[spec['name']],out,model=plan['model'],workers=plan['workers'],
                        conditions=spec['conditions'],provider=plan['provider'],methods=spec['methods'],
                        max_tokens=plan['max_tokens'],max_cost_cny=plan['max_cost_cny'],ledger_path=plan['ledger'])
            evaluate(out)
            analyze(out)
            expected={(q['qid'],c,m) for q in manifests[spec['name']]['questions'] for c in spec['conditions'] for m in spec['methods']}
            failed=sum(records.get(key,{}).get('status')!='ok' for key in expected)
            if failed:
                save_json('results/final-status.json',{'plan_id':plan['plan_id'],'status':'incomplete',
                          'stopped_run':spec['name'],'missing_or_failed_outputs':failed})
                raise SystemExit('Stopped on incomplete run. Inspect errors/ledger before resuming; successes are cached.')
        save_json('results/final-status.json',{'plan_id':plan['plan_id'],'status':'experiments_complete',
                  'human_review':'pending','final_report':'pending_after_analysis'})
        print('Experiments completed. Independent evidence review and final report still require completion.')


if __name__=='__main__': main()
