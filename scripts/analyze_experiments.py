"""Recompute complete-suite results and ablation contrasts from immutable outputs."""
import csv,hashlib,json,os,sys
from collections import Counter
from pathlib import Path
project=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(project))
from memorylab.analysis import paired_interval
from memorylab.data import save_json,digest
from memorylab.evaluation import scores,mean,write_csv
from memorylab.experiment import latest_records
from memorylab.retrieval import read_manifest
out=project/'results/final-analysis'
out.mkdir(exist_ok=True)
plan=json.loads((project/'data/processed/final-plan.json').read_text())
all_runs={};completion=[];summaries=[];provenance={}
current_source=digest({p.name:p.read_text() for p in (project/'memorylab').glob('*.py')})
for spec in plan['runs']:
 directory=project/'results'/spec['name']
 if not (directory/'run.json').exists(): raise SystemExit('Still waiting for '+spec['name'])
 metadata=json.loads((directory/'run.json').read_text())
 assert metadata['source_sha256']==current_source, 'Recorded source no longer matches running implementation'
 config=metadata['config']
 manifest=read_manifest(directory/'manifest.json')
 assert config['manifest_id']==spec['manifest_id']==manifest['manifest_id']
 assert config['provider']=='deepseek' and config['requested_model']=='deepseek-flash'
 records=latest_records(directory/'predictions.jsonl')
 expected={(q['qid'],c,m) for q in manifest['questions'] for c in spec['conditions'] for m in spec['methods']}
 missing=[key for key in expected if records.get(key,{}).get('status')!='ok']
 completion.append({'run':spec['name'],'expected_outputs':len(expected),'successful_outputs':len(expected)-len(missing),
                    'missing_or_failed':len(missing)})
 if missing: raise SystemExit('Incomplete run '+spec['name'])
 all_runs[spec['name']]={'manifest':manifest,'records':records,'config':config}
 for c in spec['conditions']:
  for method in spec['methods']:
   qs=manifest['questions'];rs=[records[(q['qid'],c,method)] for q in qs]
   sc=[scores(r['output']['answer'],q['answer']) for r,q in zip(rs,qs)]
   answered=[not r['output']['abstain'] for r in rs]
   summaries.append({'run':spec['name'],'condition':c,'method':method,'n':len(qs),
       'em':mean([s[0] for s in sc]),'token_f1':mean([s[1] for s in sc]),'coverage':mean(answered),
       'n_answered':sum(answered),'f1_answered':mean([s[1] for s,a in zip(sc,answered) if a])})
 for name in ['manifest.json','run.json','predictions.jsonl']:
  provenance[str(Path(spec['name'])/name)]=hashlib.sha256((directory/name).read_bytes()).hexdigest()
configs=[r['config'] for r in all_runs.values()]
for key in ['provider','base_url','requested_model','request_parameters','prompt_sha256']:
 assert all(c[key]==configs[0][key] for c in configs)
main=all_runs['final-main']; sub=all_runs['final-controls']['manifest']['questions']
for q in sub:
 for method in ['baseline','evidence_aware']:
  assert main['records'][(q['qid'],'normal',method)]['output']==all_runs['final-controls']['records'][(q['qid'],'normal',method)]['output']
# Same 24 questions for k/noise comparisons; never compare 24 against all 96.
ablations=[]
for runname,conditions in [('final-controls',['normal']),('final-retrieval',['k3','k10']),('final-noise',['noise2','noise5','noise10'])]:
 selected=all_runs[runname]
 for condition in conditions:
  for method in selected['config']['methods']:
   if runname=='final-controls' and method=='baseline': continue
   reference_method='baseline' if runname=='final-controls' else method
   for metric in ['em','token_f1','coverage']:
    pairs=[];ref_values=[];new_values=[]
    for q in selected['manifest']['questions']:
     reference=main['records'][(q['qid'],'normal',reference_method)]['output']
     treatment=selected['records'][(q['qid'],condition,method)]['output']
     def value(o):
      s=scores(o['answer'],q['answer'])
      return {'em':s[0],'token_f1':s[1],'coverage':float(not o['abstain'])}[metric]
     x,y=value(reference),value(treatment)
     ref_values.append(x);new_values.append(y);pairs.append((q['sample_id'],y-x))
    ablations.append({'run':runname,'condition':condition,'method':method,'reference_method':reference_method,
        'reference_condition':'normal_k5_no_noise','metric':metric,'n_paired':len(pairs),
        'reference_mean':mean(ref_values),'treatment_mean':mean(new_values),**paired_interval(pairs)})
ledger_events=[json.loads(line) for line in (project/plan['ledger']).read_text().splitlines()]
ledger={e['attempt_id']:e for e in ledger_events}
assert all(e['event']=='settled' for e in ledger.values())
usage={'api_attempts':len(ledger),'recorded_error_attempts':sum(e.get('error') is not None for e in ledger.values()),
       'conservative_cny':sum(e['charged_cny'] for e in ledger.values()),
       'prompt_tokens':sum(e['usage'].get('prompt_tokens',0) for e in ledger.values()),
       'completion_tokens':sum(e['usage'].get('completion_tokens',0) for e in ledger.values()),
       'prompt_cache_hit_tokens':sum(e['usage'].get('prompt_cache_hit_tokens',0) for e in ledger.values()),
       'prompt_cache_miss_tokens':sum(e['usage'].get('prompt_cache_miss_tokens',0) for e in ledger.values()),
       'usage_unknown_attempts':sum(not e['usage_known'] for e in ledger.values()),
       'observed_models':sorted({e.get('model') for e in ledger.values() if e.get('model')}),
       'started_utc':ledger_events[0]['time_utc'],'finished_utc':ledger_events[-1]['time_utc']}
# This formula is only an estimate at the verified peak tariffs; actual bill is separate.
usage['estimated_peak_cny_with_provider_cache']=(usage['prompt_cache_hit_tokens']*.04+usage['prompt_cache_miss_tokens']*2+usage['completion_tokens']*8)/1e6
write_csv(out/'completion.csv',completion);write_csv(out/'results.csv',summaries);write_csv(out/'ablation_contrasts.csv',ablations)
save_json(out/'usage.json',usage)
save_json(out/'verification.json',{'plan_id':plan['plan_id'],'completion':completion,
     'current_source_matches_all_runs':True,'cross_run_parameters_match':True,'reused_control_outputs_match_main':True,'source_sha256':provenance,
     'note':'No sample replacement, model/prompt change or post-hoc tuning during this suite.'})
# Compact readable plots generated directly from measured records.
os.environ.setdefault('MPLCONFIGDIR','/private/tmp/arin5203-final-mpl')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
colors={'baseline':'#366A9B','evidence_aware':'#C16C37'}
fig,axes=plt.subplots(1,2,figsize=(9,3.6),layout='constrained')
for axis,metric,title in zip(axes,['token_f1','coverage'],['Answer token F1','Answer coverage']):
 for offset,method in [(-.18,'baseline'),(.18,'evidence_aware')]:
  selected=[next(r for r in summaries if r['run']=='final-main' and r['condition']==c and r['method']==method)
            for c in ['normal','evidence_removed','noisy']]
  axis.bar([i+offset for i in range(3)],[r[metric]*100 for r in selected],width=.36,label=method.replace('_',' '),color=colors[method])
 axis.set_xticks(range(3),['Normal','Evidence removed','Distractors'])
 axis.set_title(title);axis.set_ylabel('%');axis.set_ylim(0,100 if metric=='coverage' else 60)
 axis.spines[['top','right']].set_visible(False);axis.grid(axis='y',alpha=.15);axis.set_axisbelow(True)
axes[0].legend(fontsize=8)
fig.suptitle('96 held-out questions per condition; all outputs successful')
fig.savefig(out/'main_results.png',dpi=180);plt.close(fig)
fig,axes=plt.subplots(1,2,figsize=(9,3.6),layout='constrained')
for axis,conditions,xs,title in [(axes[0],['k3','normal','k10'],[3,5,10],'Retrieval size'),
                                (axes[1],['normal','noise2','noise5','noise10'],[0,2,5,10],'Appended distractors')]:
 for method in ['baseline','evidence_aware']:
  values=[]
  for c in conditions:
   if c=='normal':
    rs=[main['records'][(q['qid'],'normal',method)] for q in sub]
    values.append(mean([scores(r['output']['answer'],q['answer'])[1] for r,q in zip(rs,sub)])*100)
   else:
    values.append(next(r['token_f1'] for r in summaries if r['condition']==c and r['method']==method)*100)
  axis.plot(xs,values,marker='o',color=colors[method],label=method.replace('_',' '))
 axis.set_title(title);axis.set_xticks(xs);axis.set_ylabel('Token F1 (%)');axis.set_ylim(0,60)
 axis.spines[['top','right']].set_visible(False);axis.grid(alpha=.15)
axes[0].legend(fontsize=8)
fig.suptitle('Prespecified 24-question subset; same questions at every setting')
fig.savefig(out/'ablations.png',dpi=180);plt.close(fig)
print(json.dumps({'completion':completion,'usage':usage,'main_results':[r for r in summaries if r['run']=='final-main']},indent=2))
