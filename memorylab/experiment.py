"""Paired, resumable runs. Invalid outputs are errors, never successful abstentions."""
import concurrent.futures
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import prompts
from .data import digest, save_json
from .llm import ChatClient


def run_one(client, question, condition, method):
    if method not in {"baseline", "evidence_aware", "reminder", "gate_only"}:
        raise ValueError("Unknown method")
    context = question["contexts"][condition]
    allowed = {d for c in context for d in c["dia_ids"]}
    calls = []
    check = None
    if method in {"evidence_aware", "gate_only"}:
        checked = client.call(prompts.CHECK, prompts.user_content(question["question"], context), "check", allowed)
        calls.append(checked)
        check = checked["output"]
        if not check["sufficient"]:
            return {"output": {"abstain": True, "answer": "", "citations": []}, "check": check, "calls": calls}
        # Keep the original context for generation; expose selected IDs as an assessment.
        # This holds input memory constant rather than confounding the intervention with truncation.
        user = prompts.user_content(question["question"], context)
        if method == "evidence_aware":
            user += "\nEvidence assessment (verify against memories): " + json.dumps(check)
    else:
        user = prompts.user_content(question["question"], context)
    answered = client.call(prompts.REMINDER if method == "reminder" else prompts.ANSWER, user, "answer", allowed)
    calls.append(answered)
    return {"output": answered["output"], "check": check, "calls": calls}


def latest_records(path):
    records = {}
    if Path(path).exists():
        for line in Path(path).read_text().splitlines():
            if line.strip():
                record = json.loads(line)
                records[(record["qid"], record["condition"], record["method"])] = record
    return records


def run(manifest, out_dir, model=None, workers=3, conditions=None, provider=None, methods=None, max_tokens=768, max_cost_cny=None, ledger_path=None):
    if workers < 1 or workers > 8:
        raise ValueError("workers must be between 1 and 8")
    conditions = conditions or ["normal", "evidence_removed", "noisy"]
    methods = methods or ["baseline", "evidence_aware"]
    if not methods or any(m not in {"baseline", "evidence_aware", "reminder", "gate_only"} for m in methods):
        raise ValueError("Unknown or empty method list")
    if any(c not in q["contexts"] for q in manifest["questions"] for c in conditions):
        raise ValueError("Condition is absent from manifest")
    if len(set(methods)) != len(methods) or len(set(conditions)) != len(conditions):
        raise ValueError("Methods and conditions must not contain duplicates")
    client = ChatClient(model=model, provider=provider, max_tokens=max_tokens,
                        max_cost_cny=max_cost_cny, ledger_path=ledger_path or Path(out_dir) / "requests.jsonl")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    config = {"manifest_id": manifest["manifest_id"], **client.public_config(), "conditions": conditions,
              "methods": methods, "prompt_sha256": digest([prompts.ANSWER, prompts.CHECK, prompts.REMINDER])}
    meta_path = out / "run.json"
    if meta_path.exists():
        if json.loads(meta_path.read_text())["config"] != config:
            raise ValueError("Run configuration differs. Use a new output directory.")
    else:
        try:
            revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        except (OSError, subprocess.CalledProcessError):
            revision = None
        code = {p.name: p.read_text() for p in Path(__file__).parent.glob("*.py")}
        save_json(meta_path, {"config": config, "created_at": datetime.now(timezone.utc).isoformat(),
                             "git_revision": revision, "source_sha256": digest(code)})
    # This stores references and public benchmark excerpts, not secrets.
    save_json(out / "manifest.json", manifest)
    destination = out / "predictions.jsonl"
    existing = latest_records(destination)
    tasks = [(q, c, m) for q in manifest["questions"] for c in conditions
             for m in methods
             if existing.get((q["qid"], c, m), {}).get("status") != "ok"]
    print(f"Pending {len(tasks)} outputs; upper bound {sum(3 if m in {'baseline', 'reminder'} else 6 for _, _, m in tasks)} API requests including retries.", flush=True)

    def execute(task):
        question, condition, method = task
        record = {"qid": question["qid"], "condition": condition, "method": method}
        try:
            result = run_one(client, question, condition, method)
            return {**record, "status": "ok", **result}
        except Exception as exc:
            # Error text originates from our sanitized client, not provider response bodies.
            return {**record, "status": "error", "error": str(exc), "error_type": type(exc).__name__}

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(execute, task) for task in tasks]
        for index, future in enumerate(concurrent.futures.as_completed(futures), 1):
            record = future.result()
            with destination.open("a") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"[{index}/{len(tasks)}] {record['qid']} {record['condition']} {record['method']} {record['status']}", flush=True)
    return latest_records(destination)
