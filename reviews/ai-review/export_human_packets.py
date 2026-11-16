"""Create unfilled, method-blinded human review packets; never invent human labels."""
import csv,json,random
from pathlib import Path
root=Path(__file__).parent
project=Path(__file__).resolve().parents[2]
manifest=json.loads((project/'results/final-main/manifest.json').read_text())
qs={q['qid']:q for q in manifest['questions']}
outputs=json.loads((root/'blind_outputs.json').read_text())
contexts=json.loads((root/'context_judgments.json').read_text())['labels']
out=root/'human_packets';out.mkdir(exist_ok=True)
def write(path, rows):
 if path.exists(): return  # Preserve any existing human annotations.
 with path.open('w',newline='') as handle:
  writer=csv.DictWriter(handle,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
for reviewer,seed in [('A',520319),('B',520320)]:
 rng=random.Random(seed)
 context_rows=[]
 for c in contexts:
  q=qs[c['qid']]
  context_rows.append({'qid':c['qid'],'condition':c['condition'],'question':q['question'],'reference_answer':q['answer'],
       'context':'\n\n'.join(x['text'] for x in q['contexts'][c['condition']]),
       'context_sufficient':'','supporting_ids':'','notes':'','reviewer':''})
 rng.shuffle(context_rows)
 answer_rows=[]
 for output in outputs:
  q=qs[output['qid']]
  answer_rows.append({**output,'citations':json.dumps(output['citations']),'reference_answer':q['answer'],
       'context':'\n\n'.join(x['text'] for x in q['contexts'][output['condition']]),
       'answer_supported':'','citations_support_answer':'','answers_requested_question':'','notes':'','reviewer':''})
 rng.shuffle(answer_rows)
 write(out/f'reviewer_{reviewer}_contexts.csv',context_rows)
 write(out/f'reviewer_{reviewer}_answers.csv',answer_rows)
print('Created two blank human packets: 36 contexts and 72 outputs each; no AI labels exposed.')
