import concurrent.futures
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from memorylab.analysis import merge_review, paired_interval
from memorylab.budget import BudgetExceeded, BudgetLedger
from memorylab.data import save_json, select_questions
from memorylab.experiment import run_one
from memorylab.llm import ChatClient
from test_pipeline import sample


class FinalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_exclusion_does_not_reassign_conversations(self):
        data = [sample(str(i)) for i in range(10)]
        all_q, original = select_questions(data, 'eval', 100)
        excluded = {q['qid'] for q in all_q[:3]}
        selected, info = select_questions(data, 'eval', 100, exclude_qids=excluded)
        self.assertEqual(info['conversation_ids'], original['conversation_ids'])
        self.assertTrue(excluded.isdisjoint(q['qid'] for q in selected))
        self.assertEqual(len(selected), len(all_q)-3)

    def test_cluster_interval_preserves_pairs(self):
        result = paired_interval([('a', .2), ('a', .2), ('b', .2)], 100)
        self.assertAlmostEqual(result['ci_low'], .2)
        self.assertAlmostEqual(result['ci_high'], .2)
        self.assertIsNone(paired_interval([('a', .2)])['ci_low'])
        self.assertIsNone(paired_interval([])['difference'])

    def test_budget_resumes_and_releases_known_usage(self):
        path = self.root / 'ledger.jsonl'
        ledger = BudgetLedger(path, .1)
        payload = {'messages': [], 'max_tokens': 100}
        attempt = ledger.reserve(payload)
        reserved = ledger.spent_cny
        self.assertGreater(reserved, 0)
        ledger.settle(attempt, {'prompt_tokens': 10, 'completion_tokens': 5})
        self.assertAlmostEqual(ledger.spent_cny, .00006)
        self.assertAlmostEqual(BudgetLedger(path, .1).spent_cny, .00006)

    def test_unknown_usage_keeps_reservation_after_restart(self):
        path = self.root / 'ledger.jsonl'
        ledger = BudgetLedger(path, .1)
        attempt = ledger.reserve({'messages': [], 'max_tokens': 100})
        reserved = ledger.spent_cny
        ledger.settle(attempt, {})
        self.assertEqual(BudgetLedger(path, .1).spent_cny, reserved)

    def test_concurrent_requests_cannot_exceed_local_reservations(self):
        ledger = BudgetLedger(self.root / 'ledger', .01)
        def request(_):
            try:
                return ledger.reserve({'messages': [], 'max_tokens': 500})
            except BudgetExceeded:
                return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(request, range(20)))
        self.assertEqual(sum(x is not None for x in results), 2)
        self.assertLessEqual(ledger.spent_cny, .01)

    def test_budget_stops_before_http_request(self):
        client = ChatClient(provider='deepseek', cache_dir=self.root / 'cache',
                            ledger_path=self.root/'ledger', max_cost_cny=.00001)
        with patch.object(client, '_key', return_value='fake'), patch.object(client.opener, 'open') as request:
            with self.assertRaises(BudgetExceeded):
                client.call('JSON', 'data', 'answer', set())
            request.assert_not_called()

    def test_invalid_output_is_logged_with_usage_and_not_cached(self):
        client = ChatClient(provider='deepseek', cache_dir=self.root/'cache', ledger_path=self.root/'ledger')
        body = {'id': 'test', 'model': 'test', 'usage': {'prompt_tokens': 20, 'completion_tokens': 30},
                'choices': [{'finish_reason': 'length', 'message': {'content': '{'}}]}
        with patch.object(client, '_key', return_value='fake'), patch('memorylab.llm.time.sleep'), \
             patch.object(client.opener, 'open', side_effect=lambda *a, **k: io.BytesIO(json.dumps(body).encode())):
            with self.assertRaisesRegex(RuntimeError, 'incomplete_output'):
                client.call('JSON', 'data', 'answer', set())
        events = [json.loads(line) for line in (self.root/'ledger').read_text().splitlines()]
        self.assertEqual(sum(e['event']=='settled' for e in events), 3)
        self.assertEqual(events[-1]['finish_reason'], 'length')
        self.assertAlmostEqual(client.ledger.spent_cny, 3*(20*2+30*8)/1e6)
        self.assertFalse(list((self.root/'cache').glob('*.json')))

    def test_connection_close_retries_and_is_sanitized(self):
        import http.client
        client = ChatClient(provider='deepseek', cache_dir=self.root/'cache')
        with patch.object(client, '_key', return_value='fake'), patch('memorylab.llm.time.sleep'), \
             patch.object(client.opener, 'open', side_effect=http.client.RemoteDisconnected('sensitive error')):
            with self.assertRaisesRegex(RuntimeError, 'network_error') as ctx:
                client.call('JSON', 'data', 'answer', set())
        self.assertNotIn('sensitive', str(ctx.exception))

    def test_gate_only_does_not_pass_check_to_generation(self):
        from unittest.mock import Mock
        client = Mock()
        client.call.side_effect = [
            {'output': {'sufficient': True, 'evidence_ids': ['D1:1'], 'reason': 'support'}},
            {'output': {'abstain': False, 'answer': 'x', 'citations': ['D1:1']}}]
        q = {'question': 'Q?', 'contexts': {'normal': [{'dia_ids': ['D1:1'], 'text': 'memory'}]}}
        run_one(client, q, 'normal', 'gate_only')
        self.assertNotIn('Evidence assessment', client.call.call_args.args[1])
        self.assertEqual(client.call.call_count, 2)

    def test_review_append_preserves_labels(self):
        path = self.root/'review.csv'
        row = {'qid':'a','condition':'normal','method':'baseline','reviewer':'human','notes':'keep'}
        merge_review(path, [row])
        merge_review(path, [{**row, 'reviewer':'', 'notes':''}, {**row, 'qid':'b'}])
        with path.open() as handle: rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['notes'], 'keep')

    def test_atomic_cache_writes_under_concurrency(self):
        path = self.root/'shared.json'
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda i: save_json(path, {'i':i}), range(50)))
        self.assertIn('i', json.loads(path.read_text()))
        self.assertEqual(len(list(self.root.iterdir())), 1)

    def test_all_methods_end_to_end_offline(self):
        from memorylab.analysis import analyze
        from memorylab.data import digest
        from memorylab.experiment import run
        from memorylab.evaluation import evaluate
        class FakeClient:
            def __init__(self, **kwargs): pass
            def public_config(self): return {"provider":"test-only"}
            def call(self, system, user, kind, allowed_ids):
                output = ({"sufficient":True,"evidence_ids":["D1:1"],"reason":"support"} if kind=="check" else
                          {"abstain":False,"answer":"London","citations":["D1:1"]})
                return {"output":output,"model":"fixture","cache_hit":True,"attempts":[],"elapsed_seconds":0}
        questions=[{"qid":f"{sid}:0","sample_id":sid,"question":"Where?","answer":"London","category":4,
                    "evidence":["D1:1"],"contexts":{"normal":[{"dia_ids":["D1:1"],"text":"London"}]},
                    "retrieval_recall":{"normal":1}} for sid in ["a","b"]]
        manifest={"questions":questions}
        manifest["manifest_id"]=digest(manifest)
        with patch('memorylab.experiment.ChatClient',FakeClient), patch('memorylab.experiment.subprocess.check_output',return_value='test'), \
             patch('memorylab.evaluation.plot'):
            records=run(manifest,self.root/'run',conditions=['normal'],methods=['baseline','evidence_aware','reminder','gate_only'])
            evaluate(self.root/'run')
            contrasts=analyze(self.root/'run',100)
        self.assertEqual(len(records),8)
        self.assertTrue(all(r['status']=='ok' for r in records.values()))
        overall=[r for r in contrasts if r['category']=='all']
        self.assertEqual(len(overall),9)
        self.assertTrue(all(r['n_paired']==2 and r['difference']==0 for r in overall))
        with (self.root/'run/review.csv').open() as handle:
            self.assertEqual(len(list(csv.DictReader(handle))),8)


if __name__ == '__main__':
    unittest.main()
