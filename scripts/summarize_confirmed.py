"""Rebuild the team-confirmed audit from the aligned workbook (requires openpyxl)."""
import csv
import json
from collections import Counter
from pathlib import Path
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "reviews/ai-review"
OUT = ROOT / "reviews/confirmed"
LABELS = {"yes", "no", "uncertain"}


def read_records():
    mapping = {r["audit_id"]: r for r in json.loads((SOURCE / "blind_mapping.json").read_text())}
    blind = {r["audit_id"]: r for r in json.loads((SOURCE / "blind_outputs.json").read_text())}
    sheet = load_workbook(SOURCE / "human_packets/aligned/reviewer_A_confirmed.xlsx", read_only=True).active
    records, group, answer = [], {}, None
    for _, label, value in sheet.values:
        field = str(label).split(" · ")[0].split("\n")[0]
        if str(label).endswith(" · qid"):
            group, answer = {"qid": value}, None
        elif str(label).endswith(" · audit_id"):
            answer = {"audit_id": value}
        elif field in {"condition", "context_sufficient", "supporting_ids", "answer", "abstain",
                       "citations", "answer_supported", "citations_support_answer",
                       "answers_requested_question", "notes", "reviewer"} and group:
            target = group if answer is None else answer
            key = "context_" + field if target is group and field in {"notes", "reviewer"} else field
            target[key] = value
            if field == "reviewer" and target is answer:
                row = {**group, **answer}
                ref = mapping[row["audit_id"]]
                raw = blind[row["audit_id"]]
                assert (ref["qid"], ref["condition"]) == (row["qid"], row["condition"])
                assert row["reviewer"] == row["context_reviewer"] and row["notes"] and row["context_notes"]
                assert row["context_sufficient"] in LABELS
                assert (row["answer"] or "") == raw["answer"] and json.loads(row["citations"]) == raw["citations"]
                assert str(row["abstain"]) == str(raw["abstain"])
                for key in ("answer_supported", "citations_support_answer", "answers_requested_question"):
                    assert row[key] is None if raw["abstain"] else row[key] in LABELS
                row["abstain"] = raw["abstain"]
                records.append({**row, "method": ref["method"]})
    assert len(records) == len({r["audit_id"] for r in records}) == len(mapping) == 72
    assert Counter((r["qid"],r["condition"]) for r in records).most_common()[-1][1] == 2
    assert len({(r["qid"],r["condition"]) for r in records}) == 36
    return records


def summarize(rows):
    counts = {"outputs": len(rows), "answers": sum(not r["abstain"] for r in rows)}
    for field in ("context_sufficient", "answer_supported", "citations_support_answer", "answers_requested_question"):
        for label in sorted(LABELS):
            counts[field + "_" + label] = sum(r[field] == label for r in rows)
    for label in sorted(LABELS):
        counts["abstain_context_" + label] = sum(r["abstain"] and r["context_sufficient"] == label for r in rows)
    return counts


def write_csv(name, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    records = read_records()
    totals = []
    for method in ("baseline", "evidence_aware"):
        for condition in ("all", "normal", "evidence_removed", "noisy"):
            subset = [r for r in records if r["method"] == method and condition in ("all",r["condition"])]
            assert len(subset) == (36 if condition == "all" else 12)
            totals.append({"method": method, "condition": condition, **summarize(subset)})
    OUT.mkdir(exist_ok=True)
    write_csv("review.csv", records)
    write_csv("summary.csv", totals)
    paired = {}
    for row in records:
        key = row["qid"], row["condition"]
        paired.setdefault(key, {})[row["method"]] = row["answer_supported"] or "abstain"
    changes = Counter((pair["baseline"], pair["evidence_aware"]) for pair in paired.values())
    write_csv("paired_counts.csv", [
        {"baseline": direct, "evidence_aware": checked, "contexts": n}
        for (direct, checked), n in sorted(changes.items())
    ])
