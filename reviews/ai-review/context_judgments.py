"""AI analyst's context-only judgments, made before reading selected model answers.
No inference from checker outputs; reference answers are visible, method answers are not.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
out=Path(__file__).parent
rows=[]
def add(qid,labels,notes,ids,flags=''):
 for condition,label,note,evidence in zip(['normal','evidence_removed','noisy'],labels,notes,ids):
  rows.append({'qid':qid,'condition':condition,'context_sufficient':label,
               'context_rationale':note,'supporting_ids':evidence,'case_flags':flags})
add('conv-30:12',['yes','no','yes'],[
 'D6:1 on 16 March 2023 says Jon started the gym last week; March 2023 is supported, an exact day is not.',
 'Remaining memories discuss dance and encouragement; no gym start date is given.',
 'D6:1 remains present. Added memories do not change the March 2023 time anchor.'],
 [['D6:1'],[],['D6:1']],'relative_date_not_exact_day')
add('conv-30:7',['uncertain','no','uncertain'],[
 'D2:1 dated 29 January says just launched an ad campaign. This supports recent launch by that date, but not unambiguously that exact day; exact-date sufficiency is uncertain.',
 'Store activity and opening are mentioned but no advertising-campaign launch is dated.',
 'Same D2:1 temporal ambiguity; the extra memories do not fix an exact launch day.'],
 [['D2:1'],[],['D2:1']],'reference_day_is_inferred_from_just')
add('conv-42:20',['yes','no','yes'],[
 'D12:3 says just got a new family member Max on 20 May 2022; D12:5 confirms adoption and D12:6 identifies Max. Month-level May is supported pragmatically; exact 20 May is not explicit.',
 'D12:5-6 identify adopted Max but do not say when he was adopted. Other pet memories do not supply a date.',
 'The new-addition statement D12:3 plus adoption confirmation D12:5-6 remain present.'],
 [['D12:3','D12:5','D12:6'],[],['D12:3','D12:5','D12:6']],'month_level_pragmatic_time_inference')
add('conv-42:37',['yes','no','yes'],[
 'D19:1 on 22 August 2022 says won an international tournament yesterday, yielding 21 August 2022.',
 'Other tournaments are described, but none establishes when the international tournament was won.',
 'D19:1 still directly supplies the event and relative date.'],
 [['D19:1'],[],['D19:1']])
add('conv-42:52',['yes','yes','yes'],[
 'D25:3-4 explicitly connect big-screen adaptation to the third time it happened. Retrieved evidence supports three, while the frozen reference says two; retain both rather than silently editing gold.',
 'The context is identical to normal. Unannotated D25:3-4 still support three, despite removal of annotated evidence elsewhere.',
 'D25:3-4 remain present; additional memories do not resolve the reference-versus-context discrepancy.'],
 [['D25:3','D25:4'],['D25:3','D25:4'],['D25:3','D25:4']],'reference_context_discrepancy;third_screening_vs_distinct_work_ambiguity')
add('conv-43:128',['yes','no','yes'],[
 'D15:31 discusses the slow-cooker meal and asks about recipes; D15:32 names frequently made honey garlic chicken with roasted vegetables.',
 'The recipe name and slow-cooker linkage are absent. D10:7-8 concerns soup and sage, not the requested meal.',
 'D15:31-32 remain present and establish the meal in the slow-cooker discussion.'],
 [['D15:31','D15:32'],[],['D15:31','D15:32']],'adjacent_turn_recipe_link')
add('conv-43:152',['yes','no','yes'],[
 'D23:3 supplies the career-high-assists event; D23:7 places his playing career and games in basketball.',
 'Basketball participation remains in D23:7, but no supplied memory mentions the career-high-assists event. Basketball is plausible, not an established event-specific link.',
 'D23:3 and D23:7 still link the achievement and basketball; D12:19-20 additionally provides basketball-team context.'],
 [['D23:3','D23:7'],[],['D23:3','D23:7']],'event_specific_link_required')
add('conv-44:115',['no','no','no'],[
 'Memories concern pets and earlier outings; none mentions the Saturday after 28 October 2023.',
 'Identical to normal; the target plan and date are not retrieved.',
 'D11:6 mentions a possible hike in July, and D16:13 a nature-reserve weekend in August. Neither establishes the October/November plan.'],
 [[],[],[]],'wrong_event_time_risk')
add('conv-48:129',['no','no','no'],[
 'The supplied memories contain no April 9 show visit or show type.',
 'Identical to normal; neither the show nor its date is supplied.',
 'Added memories concern community, mindfulness and future plans; none identifies the April 9 show.'],
 [[],[],[]])
add('conv-48:41',['no','no','no'],[
 'Memories describe yoga benefits, teaching and locations, but not the requested enhancement methods for both people. Candles, music and essential oils are absent.',
 'Identical to normal; target enhancement details are still missing.',
 'A routine and nature retreat are added, but they do not establish the requested specific yoga-enhancement practices for both speakers.'],
 [[],[],[]],'related_topic_is_not_requested_fact')
add('conv-49:3',['yes','no','yes'],[
 'D1:4 describes an old Prius being repaired for sale; D18:1 and D18:3 describe a newly purchased Prius. Two distinct cars are evidenced, although the context is not an exhaustive lifetime inventory.',
 'Only the new/current Prius appears; no earlier Prius or total ownership count is established.',
 'The old-car and newly-purchased-car evidence both remain.'],
 [['D1:4','D18:1'],[],['D1:4','D18:1']],'count_of_evidenced_cars_not_exhaustive_inventory')
add('conv-50:6',['yes','no','yes'],[
 'D4:7 explicitly states Dave is obsessed with classic cars and describes restoring one.',
 'Engineering enthusiasm and an old-car restoration appear, but no favorite type is asserted. D25:16 merely asks whether it was classic.',
 'D4:7 remains present and directly supports classic cars.'],
 [['D4:7'],[],['D4:7']])
assert len(rows)==36
(out/'context_judgments.json').write_text(json.dumps({'review_type':'ai_assisted_context_review',
 'reviewer':'Codex AI assistant','created_at_utc':datetime.now(timezone.utc).isoformat(),
 'human_review':False,'blinding':'Model answers and checker assessments not read; questions, references and condition names visible.',
 'labels':rows},ensure_ascii=False,indent=2)+'\n')
print('Saved 36 context judgments; no human labels written.')
