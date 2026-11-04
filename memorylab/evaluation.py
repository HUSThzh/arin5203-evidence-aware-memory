"""Transparent pilot metrics; sufficiency/support require independently reviewed labels."""
import csv
import json
import re
import string
from collections import Counter
from pathlib import Path

from .data import save_json
from .experiment import latest_records
from .retrieval import read_manifest


def normalize(text):
    text = str(text).lower().translate(str.maketrans("", "", string.punctuation))
    return " ".join(re.sub(r"\b(a|an|the)\b", " ", text).split())


def scores(prediction, gold):
    pred, truth = normalize(prediction), normalize(gold)
    p, g = pred.split(), truth.split()
    overlap = sum((Counter(p) & Counter(g)).values())
    f1 = 2 * overlap / (len(p) + len(g)) if overlap else 0.0
    return float(pred == truth), f1


def mean(values):
    return sum(values) / len(values) if values else None


def write_csv(path, rows, fields=None):
    if not rows:
        return
    with Path(path).open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def evaluate(out_dir):
    out = Path(out_dir)
    manifest = read_manifest(out / "manifest.json")
    config = json.loads((out / "run.json").read_text())["config"]
    conditions = config["conditions"]
    records = latest_records(out / "predictions.jsonl")
    rows, per_question, review = [], [], []
    for condition in conditions:
        paired = [q for q in manifest["questions"] if all(
            records.get((q["qid"], condition, m), {}).get("status") == "ok"
            for m in ["baseline", "evidence_aware"])]
        for method in ["baseline", "evidence_aware"]:
            selected, metrics = [], []
            for q in paired:
                record = records[(q["qid"], condition, method)]
                output = record["output"]
                em, f1 = scores(output["answer"], q["answer"])
                selected.append(record)
                metrics.append((em, f1, not output["abstain"]))
                per_question.append({"qid": q["qid"], "condition": condition, "method": method,
                    "category": q["category"], "gold_answer": q["answer"], "prediction": output["answer"],
                    "abstain": output["abstain"], "em": em, "custom_token_f1": f1,
                    "annotated_evidence_recall": q["retrieval_recall"][condition]})
                review.append({"qid": q["qid"], "condition": condition, "method": method,
                    "question": q["question"], "gold_answer": q["answer"], "answer": output["answer"],
                    "abstain": output["abstain"], "citations": json.dumps(output["citations"]),
                    "context": "\n\n".join(c["text"] for c in q["contexts"][condition]),
                    "context_sufficient": "", "answer_supported": "", "citations_support_answer": "",
                    "reviewer": "", "notes": ""})
            coverage = mean([float(m[2]) for m in metrics])
            rows.append({"condition": condition, "method": method, "n_paired": len(paired),
                "n_expected": len(manifest["questions"]),
                "em_all": mean([m[0] for m in metrics]),
                "custom_token_f1_all": mean([m[1] for m in metrics]),
                "coverage": coverage, "abstention_rate": 1 - coverage if coverage is not None else None,
                "em_answered": mean([m[0] for m in metrics if m[2]]),
                "annotated_evidence_recall": mean([q["retrieval_recall"][condition] for q in paired]),
                "all_annotated_evidence_present": mean([float(q["retrieval_recall"][condition] == 1) for q in paired]),
                "successful_stage_calls": sum(len(r["calls"]) for r in selected),
                "cached_stage_calls": sum(c["cache_hit"] for r in selected for c in r["calls"]),
                "api_responses_this_run": sum(len(c["attempts"]) for r in selected for c in r["calls"] if not c["cache_hit"]),
                "prompt_tokens": sum(a["usage"].get("prompt_tokens", 0) for r in selected for c in r["calls"] if not c["cache_hit"] for a in c["attempts"]),
                "completion_tokens": sum(a["usage"].get("completion_tokens", 0) for r in selected for c in r["calls"] if not c["cache_hit"] for a in c["attempts"]),
                "n_uncached_outputs": sum(not any(c["cache_hit"] for c in r["calls"]) for r in selected),
                "mean_uncached_generation_seconds": mean([sum(c["elapsed_seconds"] for c in r["calls"]) for r in selected if not any(c["cache_hit"] for c in r["calls"])])})
    save_json(out / "metrics.json", {"aggregation": "paired successful outputs only; abstentions score zero on answerable QA",
        "f1_definition": "custom normalized token F1 without stemming; NOT the official LoCoMo scorer",
        "limitations": ["Small balanced subset, not the full benchmark", "Evidence IDs are not exhaustive semantic sufficiency labels",
                        "No human-reviewed hallucination rate until review.csv is completed",
                        "Token totals exclude local cache replay; include recorded successful stages and their retry responses, not unrecoverable network failures",
                        "Latency averages include only outputs whose stages were all uncached; report n_uncached_outputs"],
        "model_responses": sorted({c["model"] for r in records.values() if r["status"] == "ok" for c in r["calls"]}),
        "errors": [r for r in records.values() if r["status"] == "error"], "rows": rows})
    write_csv(out / "summary.csv", rows)
    write_csv(out / "per_question.csv", per_question)
    # Never overwrite the user's annotations on reevaluation.
    if not (out / "review.csv").exists():
        write_csv(out / "review.csv", review)
    save_json(out / "reviewed_metrics.json", reviewed_metrics(out / "review.csv"))
    plot(out / "comparison.png", rows)
    return rows


def reviewed_metrics(path):
    """Only explicit, attributed yes/no labels are eligible. No model self-judging."""
    result = []
    if not Path(path).exists():
        return {"status": "awaiting_review", "rows": []}
    # Spreadsheet editors may add a UTF-8 BOM and capitalize booleans/labels.
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        review = list(csv.DictReader(handle))
    for row in review:
        for field in ("context_sufficient", "answer_supported", "citations_support_answer"):
            row[field] = row[field].strip().lower()
        row["abstain"] = row["abstain"].strip().capitalize()
    for condition, method in sorted({(r["condition"], r["method"]) for r in review}):
        group = [r for r in review if r["condition"] == condition and r["method"] == method and r["reviewer"].strip()]
        insufficient = [r for r in group if r["context_sufficient"] == "no" and
                        (r["abstain"] == "True" or r["answer_supported"] in {"yes", "no"})]
        sufficient = [r for r in group if r["context_sufficient"] == "yes"]
        cited = [r for r in group if r["abstain"] == "False" and r["citations_support_answer"] in {"yes", "no"}]
        result.append({"condition": condition, "method": method,
            "n_insufficient_reviewed": len(insufficient), "n_sufficient_reviewed": len(sufficient),
            "unsupported_on_insufficient": mean([float(r["abstain"] == "False" and r["answer_supported"] == "no") for r in insufficient]),
            "false_abstention_on_sufficient": mean([float(r["abstain"] == "True") for r in sufficient]),
            "n_cited_reviewed": len(cited),
            "citation_support_rate": mean([float(r["citations_support_answer"] == "yes") for r in cited])})
    return {"status": "reviewed_subset" if any(r["n_insufficient_reviewed"] or r["n_sufficient_reviewed"] for r in result) else "awaiting_review",
            "warning": "Report reviewed denominators and selection; these need not represent the full dataset.", "rows": result}


def plot(path, rows):
    import os
    os.environ.setdefault("MPLCONFIGDIR", str(Path(".cache/matplotlib").resolve()))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    conditions = list(dict.fromkeys(r["condition"] for r in rows))
    labels = {"normal": "Normal retrieval", "evidence_removed": "Annotated evidence removed", "noisy": "Added distractors"}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3), layout="constrained")
    for axis, metric, title in zip(axes, ["custom_token_f1_all", "coverage"], ["Answer token F1 (all paired questions)", "Answer coverage"]):
        for offset, method, color in [(-0.18, "baseline", "#4f7cac"), (0.18, "evidence_aware", "#d67a3c")]:
            values = [next(r[metric] for r in rows if r["condition"] == c and r["method"] == method) for c in conditions]
            axis.bar([i + offset for i in range(len(conditions))], [v if v is not None else float("nan") for v in values],
                     width=0.36, label=method.replace("_", " "), color=color)
        axis.set_xticks(range(len(conditions)), [labels[c].replace(" ", "\n", 1) for c in conditions], fontsize=9)
        axis.set_ylim(0, 1)
        axis.set_title(title, fontsize=11)
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", alpha=0.2)
        axis.set_axisbelow(True)
    axes[0].legend(fontsize=9)
    fig.suptitle("LoCoMo pilot — descriptive results, no significance claim", fontsize=12)
    fig.savefig(path, dpi=180)
    plt.close(fig)
