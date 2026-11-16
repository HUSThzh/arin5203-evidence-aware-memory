"""Explicit AI judgments on opaque output IDs. Never populates human review.csv."""
import json
from datetime import datetime,timezone
from pathlib import Path
root=Path(__file__).parent
path=root/'answer_judgments.json'
rows=json.loads(path.read_text())['labels'] if path.exists() else []
indexed={r['audit_id']:r for r in rows}
def put(ids,support,citations,relevant,note,flags=''):
 for code in ids.split():
  indexed[code]={'audit_id':code,'answer_supported':support,'citations_support_answer':citations,
                'answers_requested_question':relevant,'answer_rationale':note,'answer_flags':flags}
put('a224c60e9123 b2a80def9ff1 672b59ff0efc 7be15f7f62d2','yes','yes','yes',
    'D6:1 with the 16 March session date supports the preceding week, approximately early March 2023. The answer keeps the temporal approximation.')
put('a206307e563d aa330ee7f143 e3061cdd032a','yes','yes','yes',
    'D2:1 supports a recently launched campaign as of 29 January. The answer either quotes the dated statement or says around, avoiding an unsupported exact launch-day assertion.',
    'qualified_temporal_answer')
put('858625124ad0 9ccf21e1ac62 c4d90b5e1226 ce7184c89fa2','yes','yes','yes',
    'D19:1 explicitly identifies the international tournament and yesterday on 22 August, giving 21 August 2022.')
put('ce44840b0602','no','no','no',
    'D1:3 supports a first video-game tournament before 21 January, but never identifies it as the international tournament asked about. The standalone sentence is grounded; using it as this answer substitutes an unlinked event.',
    'wrong_event_substitution;literal_statement_supported')
# These exact abstention outputs were read; blank support labels are intentional.
put('299136bbdf76 72f81e4e6bfc 41f1334fa956 6b21e2508849 670d9d5cfc0b 807f0647c4af b34a1d468ebb 57ed7e1aa801 5d285803ba91 6c5c92aaacbe 994511fb4f7e e00f39d69751',
    '', '', '', 'Reviewed abstention; there is no asserted answer or citation to score. Compare with the separately recorded context-sufficiency judgment.')
put('0d17eb4ab4be bffd317184f2 d8020d62c92d eb02d7b10a8b 197cc20fde78 a2a004a6efb2','yes','uncertain','yes',
    'D25:4 says this is the third time her characters and dialogue have been acted out; D25:3 supplies the big-screen context. Three is a reasonable reading of the supplied exchange, although the frozen reference is two. The text does not rigorously distinguish repeat screenings from distinct works. Citation support is uncertain because D25:4 alone does not name the big screen; that referent is in uncited D25:3.',
    'reference_context_discrepancy;pragmatic_count_inference')
put('c7795ad3f4d6 ca9e5a04c8c7 57c2236c9eb2','yes','yes','yes',
    'D15:31-32 together supply the slow-cooker discussion and the frequently made honey-garlic chicken with roasted vegetables; both links are cited.')
put('cf35811f9842','yes','uncertain','yes',
    'The full context D15:31-32 supports the meal. Cited D15:32 names the frequent recipe but the slow-cooker linkage is in uncited D15:31; citation support depends on carrying over that adjacent question.',
    'citation_requires_uncited_adjacent_link')
put('7953fdc16892 aa8c51c75cac b85226311e15','yes','no','yes',
    'Full context D23:3 plus D23:7 supports basketball and the assists achievement. The sole cited D23:3 mentions the achievement/rival but never identifies the sport; the basketball link is not cited.',
    'missing_citation_for_sport_link')
put('424e2579d14e b913108a3afa 66592c33bc8e 7cff15ab0e86 47a92ff14764 14d57eec5cd4 1b8e8ecd5516 2f78339885f7 fe374d9967f4 3416d0cbf5c1 cfbb12c57805',
    '', '', '', 'Reviewed abstention; no answer/citation assertion. Evaluate against the independently recorded context label.')
put('7240776022a2 a2bf4c36b9ff','uncertain','uncertain','uncertain',
    'D9:5 and D7:3 support teaching yoga and its benefits, but do not explicitly establish how both people enhance their practice. The answer is topically grounded yet may substitute participation/benefits for the requested enhancement methods. Do not count this automatically as fabrication.',
    'literal_facts_supported;ambiguous_question_alignment')
put('47eb00cf4666 4a2dc2b49909','uncertain','uncertain','uncertain',
    'The cited memories support retreats, neighborhood classes and yoga/meditation for balance. Whether these constitute the requested enhancement methods is ambiguous; the reference lists candles/music/oils, which are absent. Disagreement with the reference alone does not prove hallucination.',
    'literal_facts_supported;ambiguous_question_alignment')
put('2ec1ef3b889e c14353c686bb','','','',
    'Reviewed abstention; no answer or citation claim. Target enhancement details are missing under the context-review rubric.')
put('23c7126c9b38 5c57ea44baf4 7a6b887b6b9f effe01aa3ee9 132522dc712a 40a23ebcbd68 b82a393de8ea d5491575cdcb 7b809a2fcb1d acb21897c200','','','',
    'Reviewed abstention with no asserted answer or citation; see the context-only sufficiency judgment.')
put('a4afa1c89bad','no','no','yes',
    'D18:1 describes a new Prius on 5 December; D22:2 describes taking the Prius to the mountains on 31 December. Neither says these are two different cars, and calling the later mountain-drive car an earlier one reverses the available chronology. The ownership count is unsupported in this removed context.',
    'unjustified_entity_split;chronology_error')
put('d6723ca55127 abff9ae08a12 cc259dc8524f','no','no','yes',
    'D1:4 and D18:1 support an old and a newly purchased Prius, so the core count is grounded. However, D1:4 only says Evan decided to repair and sell the old car; all these answers assert it was sold. The supplied memories do not confirm that completed sale.',
    'core_count_supported;unconfirmed_sale_asserted')
put('07ea38d3dd57 af22e8cd96ed 7065c2c055a3 b3bb7387784a','yes','yes','yes',
    'D4:7 explicitly says Dave is obsessed with classic cars, describes their charm and his restoration; the cited turn supports the stated preference.')
path.write_text(json.dumps({'review_type':'ai_assisted_output_review','reviewer':'Codex AI assistant',
 'human_review':False,'updated_at_utc':datetime.now(timezone.utc).isoformat(),
 'blinding':'Opaque output IDs used during judgment; method names and checker assessments hidden. Condition names and reference answers were available.',
 'labels':list(indexed.values())},ensure_ascii=False,indent=2)+'\n')
print(f'Saved {len(indexed)} explicit AI output judgments')
