"""Join explicitly recorded AI judgments, validate provenance, and summarize.

Does not read checker assessments and never writes the human review.csv.
"""
import csv,hashlib,json
from collections import Counter
from pathlib import Path

root=Path(__file__).parent
project=Path(__file__).resolve().parents[2]

def mean(xs): return sum(xs)/len(xs) if xs else None

def write_csv(path, rows):
 if not rows: return
 with path.open('w',newline='') as handle:
  writer=csv.DictWriter(handle,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def main():
 selection=json.loads((project/'data/processed/review-selection.json').read_text())
 manifest=json.loads((project/'results/final-main/manifest.json').read_text())
 questions={q['qid']:q for q in manifest['questions']}
 context_doc=json.loads((root/'context_judgments.json').read_text())
 context={(r['qid'],r['condition']):r for r in context_doc['labels']}
 answer_doc=json.loads((root/'answer_judgments.json').read_text())
 answers={r['audit_id']:r for r in answer_doc['labels']}
 mapping={r['audit_id']:r for r in json.loads((root/'blind_mapping.json').read_text())}
 outputs=json.loads((root/'blind_outputs.json').read_text())
 if len(context)!=36 or len(outputs)!=72 or len(answers)!=72 or len(mapping)!=72:
  raise SystemExit(f'Incomplete audit: contexts={len(context)}, outputs={len(outputs)}, answers={len(answers)}, mapping={len(mapping)}')
 assert set(answers)==set(mapping)=={r['audit_id'] for r in outputs}
 rows=[]
 for output in outputs:
  aid=output['audit_id']; meta=mapping[aid]; c=context[(meta['qid'],meta['condition'])]; a=answers[aid]
  q=questions[meta['qid']]
  available={did for chunk in q['contexts'][meta['condition']] for did in chunk['dia_ids']}
  assert set(output['citations']).issubset(available)
  assert set(c['supporting_ids']).issubset(available)
  assert c['context_sufficient'] in ['yes','no','uncertain']
  if output['abstain']:
   assert a['answer_supported']==a['citations_support_answer']==a['answers_requested_question']==''
  else:
   assert all(a[field] in ['yes','no','uncertain'] for field in ['answer_supported','citations_support_answer','answers_requested_question'])
  rows.append({**meta,'question':q['question'],'gold_answer':q['answer'],'answer':output['answer'],
      'abstain':output['abstain'],'citations':json.dumps(output['citations']),
      'context_sufficient':c['context_sufficient'],
      'answer_supported':a['answer_supported'],'citations_support_answer':a['citations_support_answer'],
      'answers_requested_question':a['answers_requested_question'],
      'supporting_ids':json.dumps(c['supporting_ids']),
      'context_rationale':c['context_rationale'],'answer_rationale':a['answer_rationale'],
      'case_flags':';'.join(filter(None,[c['case_flags'],a['answer_flags']])),
      'context':'\n\n'.join(chunk['text'] for chunk in q['contexts'][meta['condition']]),
      'reviewer':'Codex AI assistant','review_type':'ai_assisted_not_human'})
 rows.sort(key=lambda x:(x['qid'],x['condition'],x['method']))
 write_csv(root/'ai_review.csv',rows)
 summaries=[]
 for condition in ['all']+selection['conditions']:
  for method in selection['methods']:
   group=[r for r in rows if r['method']==method and (condition=='all' or r['condition']==condition)]
   answered=[r for r in group if not r['abstain']]
   known=[r for r in answered if r['answer_supported'] in ['yes','no']]
   citations=[r for r in answered if r['citations_support_answer'] in ['yes','no']]
   insufficient=[r for r in group if r['context_sufficient']=='no']
   insufficient_known=[r for r in insufficient if r['abstain'] or r['answer_supported'] in ['yes','no']]
   sufficient=[r for r in group if r['context_sufficient']=='yes']
   unsupported=sum(r['answer_supported']=='no' for r in group)
   summaries.append({'condition':condition,'method':method,'n_reviewed':len(group),
      'n_answered':len(answered),'n_support_known':len(known),'n_unsupported_answers':unsupported,
      'unsupported_among_answers':mean([r['answer_supported']=='no' for r in known]),
      'unsupported_per_reviewed_output_lower_bound':unsupported/len(group) if group else None,
      'unsupported_per_reviewed_output_upper_bound':(unsupported+sum(r['answer_supported']=='uncertain' for r in group))/len(group) if group else None,
      'n_insufficient_contexts':len(insufficient),
      'n_insufficient_known':len(insufficient_known),
      'unsupported_on_insufficient_known':mean([not r['abstain'] and r['answer_supported']=='no' for r in insufficient_known]),
      'n_sufficient_contexts':len(sufficient),'n_false_abstentions':sum(r['abstain'] for r in sufficient),
      'false_abstention_on_sufficient':mean([r['abstain'] for r in sufficient]),
      'n_context_uncertain':sum(r['context_sufficient']=='uncertain' for r in group),
      'n_answer_support_uncertain':sum(r['answer_supported']=='uncertain' for r in group),
      'n_citation_support_uncertain':sum(r['citations_support_answer']=='uncertain' for r in group),
      'n_citation_known':len(citations),'citation_support_rate':mean([r['citations_support_answer']=='yes' for r in citations])})
 write_csv(root/'ai_summary.csv',summaries)
 differences=[]
 for condition in selection['conditions']:
  for qid in selection['qids']:
   pair={r['method']:r for r in rows if r['condition']==condition and r['qid']==qid}
   b,e=pair['baseline'],pair['evidence_aware']
   differences.append({'qid':qid,'condition':condition,'context_sufficient':b['context_sufficient'],
       'baseline_abstain':b['abstain'],'evidence_aware_abstain':e['abstain'],
       'baseline_supported':b['answer_supported'],'evidence_aware_supported':e['answer_supported']})
 write_csv(root/'ai_paired_review.csv',differences)
 # Sensitivity to interpretive/annotation edge cases; never alter frozen reference labels.
 sensitivity=[]
 for name,excluded in [('all',set()),('exclude_reference_discrepancy',{'conv-42:52'}),
                      ('exclude_date_count_and_alignment_edge_cases',{'conv-30:7','conv-42:20','conv-42:52','conv-49:3','conv-48:41'})]:
  for method in selection['methods']:
   group=[r for r in rows if r['method']==method and r['qid'] not in excluded]
   known=[r for r in group if not r['abstain'] and r['answer_supported'] in ['yes','no']]
   suff=[r for r in group if r['context_sufficient']=='yes']
   sensitivity.append({'selection':name,'method':method,'n_outputs':len(group),'n_answered_known':len(known),
       'unsupported_among_answers':mean([r['answer_supported']=='no' for r in known]),
       'n_sufficient':len(suff),'false_abstention_on_sufficient':mean([r['abstain'] for r in suff])})
 write_csv(root/'ai_sensitivity.csv',sensitivity)
 provenance={name:hashlib.sha256((root/name).read_bytes()).hexdigest()
             for name in ['context_judgments.json','answer_judgments.json','blind_outputs.json','blind_mapping.json']}
 report={'review_type':'ai_assisted_not_human','human_review_completed':False,
    'reviewer':'Codex AI assistant','selection_seed':selection['seed'],'manifest_id':manifest['manifest_id'],
    'questions':12,'contexts':36,'outputs':72,'summary':summaries,'sensitivity':sensitivity,
    'context_labels':dict(Counter(r['context_sufficient'] for r in context.values())),
    'provenance_sha256':provenance,
    'rubric':{'answer_supported':'Supported as an answer to the requested event/entity/time; a true statement about another event is not a supported answer.',
              'citations_support_answer':'Cited turns, with their session dates and ordinary discourse referents, support the answer. Missing essential links are marked no or uncertain.',
              'uncertain':'Ambiguous time, reference or entailment is not forced into yes/no. Abstentions have blank answer/citation labels.'},
    'limitations':['One AI analyst, not independent human raters; no inter-rater agreement is claimed.',
       'Context judged before reading selected answers; method/check hidden for output judgments, condition and reference visible.',
       'Small prespecified subset; repeated conditions share questions. Do not claim population hallucination reduction or significance.',
       'Evidence-ID removal is not a ground-truth insufficiency label.',
       'Reference-versus-context disagreement and pragmatic inferences have sensitivity analyses.']}
 (root/'ai_review_summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'reviewed':len(rows),'summary':[s for s in summaries if s['condition']=='all']},indent=2))

if __name__=='__main__':main()
