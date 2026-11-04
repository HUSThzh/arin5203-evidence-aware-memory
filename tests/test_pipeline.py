import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from memorylab.data import chunks, digest, save_json, select_questions
from memorylab.evaluation import evaluate, reviewed_metrics, scores
from memorylab.experiment import run_one
from memorylab.llm import validate
from memorylab.prompts import user_content
from memorylab.retrieval import evidence_recall, make_conditions, read_manifest


def sample(sid):
    return {"sample_id": sid, "conversation": {"session_1_date_time": "8 May 2023",
        "session_1": [{"dia_id": "D1:1", "speaker": "A", "text": "I went yesterday."},
                      {"dia_id": "D1:2", "speaker": "B", "text": "Where?"}]},
        "qa": [{"category": 2, "question": "When?", "answer": "7 May 2023", "evidence": ["D1:1"]}]}


class PipelineTests(unittest.TestCase):
    def test_conversation_split_has_no_overlap(self):
        data = [sample(str(i)) for i in range(10)]
        dev, a = select_questions(data, "dev", 20)
        test, b = select_questions(data, "eval", 20)
        self.assertTrue(set(a["conversation_ids"]).isdisjoint(b["conversation_ids"]))
        self.assertEqual(len(dev) + len(test), 10)
        self.assertEqual(select_questions(data, "eval", 20)[0], test)

    def test_invalid_evidence_excluded(self):
        data = [sample(str(i)) for i in range(10)]
        for item in data:
            item["qa"][0]["evidence"] = ["D999:9"]
        selected, meta = select_questions(data)
        self.assertEqual(selected, [])
        self.assertEqual(meta["rejected"]["missing_or_invalid_evidence"], 8)

    def test_chunks_keep_dates_speakers_and_ids(self):
        result = chunks(sample("x"))
        self.assertEqual(result[0]["dia_ids"], ["D1:1", "D1:2"])
        self.assertIn("8 May 2023", result[0]["text"])
        self.assertIn("[D1:1] A:", result[0]["text"])

    def test_conditions_preserve_normal_and_remove_all_gold_chunks(self):
        ranked = [{"id": str(i), "dia_ids": [f"D1:{i}"], "text": str(i)} for i in range(10)]
        before = json.dumps(ranked)
        conditions = make_conditions(ranked, ["D1:1", "D1:3"], 5, 2, 42)
        self.assertEqual(conditions["normal"], ranked[:5])
        self.assertEqual(len(conditions["evidence_removed"]), 5)
        self.assertEqual(evidence_recall(conditions["evidence_removed"], ["D1:1", "D1:3"]), 0)
        self.assertTrue(set(c["id"] for c in conditions["normal"]).issubset(c["id"] for c in conditions["noisy"]))
        self.assertEqual(before, json.dumps(ranked))
        self.assertEqual(conditions, make_conditions(ranked, ["D1:1", "D1:3"], 5, 2, 42))

    def test_prompt_does_not_contain_gold_or_category(self):
        text = user_content("Where?", [{"text": "history", "gold_answer": "SECRET"}])
        self.assertEqual(json.loads(text), {"question": "Where?", "memories": ["history"]})

    def test_schema_rejects_invented_citation_and_string_boolean(self):
        for output in [{"abstain": False, "answer": "X", "citations": ["D9:9"]},
                       {"abstain": "false", "answer": "X", "citations": ["D1:1"]},
                       {"abstain": True, "answer": "X", "citations": []}]:
            with self.assertRaises(ValueError):
                validate(output, "answer", {"D1:1"})

    def test_sufficient_check_requires_evidence(self):
        with self.assertRaises(ValueError):
            validate({"sufficient": True, "evidence_ids": [], "reason": "yes"}, "check", {"D1:1"})

    def test_abstention_is_not_perfect_answer(self):
        self.assertEqual(scores("", "London"), (0.0, 0.0))
        self.assertEqual(scores("The London!", "London"), (1.0, 1.0))
        self.assertAlmostEqual(scores("red blue", "red green")[1], 0.5)

    def test_checker_abstention_skips_generation(self):
        class FakeClient:
            calls = 0
            def call(self, *_):
                self.calls += 1
                return {"output": {"sufficient": False, "evidence_ids": [], "reason": "missing"}}
        client = FakeClient()
        result = run_one(client, {"question": "Q?", "contexts": {"normal": chunks(sample("x"))}}, "normal", "evidence_aware")
        self.assertTrue(result["output"]["abstain"])
        self.assertEqual(client.calls, 1)

    def test_manifest_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "manifest.json"
            body = {"questions": []}
            save_json(p, {**body, "manifest_id": digest(body)})
            self.assertEqual(read_manifest(p)["questions"], [])
            save_json(p, {"questions": [1], "manifest_id": digest(body)})
            with self.assertRaises(ValueError):
                read_manifest(p)

    def test_partial_pair_is_not_scored_and_review_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            q = {"qid": "q1", "question": "Where?", "answer": "London", "category": 4,
                 "contexts": {"normal": []}, "retrieval_recall": {"normal": 0}}
            body = {"questions": [q]}
            save_json(out / "manifest.json", {**body, "manifest_id": digest(body)})
            save_json(out / "run.json", {"config": {"conditions": ["normal"]}})
            record = {"qid": "q1", "condition": "normal", "method": "baseline", "status": "ok",
                      "output": {"abstain": True, "answer": "", "citations": []}, "calls": []}
            (out / "predictions.jsonl").write_text(json.dumps(record) + "\n")
            with patch("memorylab.evaluation.plot"):
                rows = evaluate(out)
            self.assertEqual(rows[0]["n_paired"], 0)
            self.assertIsNone(rows[0]["coverage"])
            self.assertEqual(json.loads((out / "reviewed_metrics.json").read_text())["status"], "awaiting_review")
            call = {"model": "test", "cache_hit": False, "elapsed_seconds": 1,
                    "attempts": [{"usage": {"prompt_tokens": 10, "completion_tokens": 2}}]}
            record["calls"] = [call]
            other = {**record, "method": "evidence_aware", "calls": [{**call, "cache_hit": True}]}
            (out / "predictions.jsonl").write_text(json.dumps(record) + "\n" + json.dumps(other) + "\n")
            with patch("memorylab.evaluation.plot"):
                rows = evaluate(out)
            self.assertEqual(rows[0]["prompt_tokens"], 10)
            self.assertEqual(rows[1]["prompt_tokens"], 0)
            self.assertEqual(rows[1]["cached_stage_calls"], 1)
            self.assertIsNone(rows[1]["mean_uncached_generation_seconds"])
            review = out / "review.csv"
            preserved = review.read_text() + "\n"
            review.write_text(preserved)
            with patch("memorylab.evaluation.plot"):
                evaluate(out)
            self.assertEqual(review.read_text(), preserved)

    def test_reviewed_denominators_only_use_explicit_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "review.csv"
            rows = [dict(condition="normal", method="baseline", reviewer="A", context_sufficient="no",
                         abstain="False", answer_supported="no", citations_support_answer="no"),
                    dict(condition="normal", method="baseline", reviewer="", context_sufficient="no",
                         abstain="False", answer_supported="no", citations_support_answer="no")]
            with path.open("w") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader(); writer.writerows(rows)
            metrics = reviewed_metrics(path)["rows"][0]
            self.assertEqual(metrics["n_insufficient_reviewed"], 1)
            self.assertEqual(metrics["unsupported_on_insufficient"], 1)

    def test_spreadsheet_export_preserves_reviewed_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "review.csv"
            rows = [dict(condition="normal", method="baseline", reviewer="A", context_sufficient=" NO ",
                         abstain="FALSE", answer_supported=" No ", citations_support_answer="NO"),
                    dict(condition="normal", method="baseline", reviewer="A", context_sufficient="YES",
                         abstain="TRUE", answer_supported="", citations_support_answer=""),
                    dict(condition="normal", method="baseline", reviewer="A", context_sufficient="UNCERTAIN",
                         abstain="FALSE", answer_supported="uncertain", citations_support_answer="uncertain")]
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            metrics = reviewed_metrics(path)["rows"][0]
            self.assertEqual(metrics["n_insufficient_reviewed"], 1)
            self.assertEqual(metrics["n_sufficient_reviewed"], 1)
            self.assertEqual(metrics["unsupported_on_insufficient"], 1)
            self.assertEqual(metrics["false_abstention_on_sufficient"], 1)
            self.assertEqual(metrics["n_cited_reviewed"], 1)
            self.assertEqual(metrics["citation_support_rate"], 0)


if __name__ == "__main__":
    unittest.main()
