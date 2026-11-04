"""Paired, resumable runs. Invalid outputs are errors, never successful abstentions."""
import concurrent.futures
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import prompts
from .data import digest, save_json
from .llm import DeepSeek


def run_one(client, question, condition, method):
    context = question["contexts"][condition]
    allowed = {d for c in context for d in c["dia_ids"]}
    calls = []
    check = None
    if method == "evidence_aware":
        checked = client.call(prompts.CHECK, prompts.user_content(question["question"], context), "check", allowed)
        calls.append(checked)
        check = checked["output"]
        if not check["sufficient"]:
            return {"output": {"abstain": True, "answer": "", "citations": []}, "check": check, "calls": calls}
        # Keep the original context for generation; expose selected IDs as an assessment.
        # This holds input memory constant rather than confounding the intervention with truncation.
        user = prompts.user_content(question["question"], context)
        user += "\nEvidence assessment (verify against memories): " + json.dumps(check)
    else:
        user = prompts.user_content(question["question"], context)
    answered = client.call(prompts.ANSWER, user, "answer", allowed)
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


def run(manifest, out_dir, model=None, workers=3, conditions=None):
    if workers < 1 or workers > 8:
        raise ValueError("workers must be between 1 and 8")
    conditions = conditions or ["normal", "evidence_removed", "noisy"]
    client = DeepSeek(model=model)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    config = {"manifest_id": manifest["manifest_id"], "requested_model": client.model,
              "base_url": client.base_url, "thinking": "disabled", "temperature": 0,
              "max_tokens": 768, "conditions": conditions,
              "prompt_sha256": digest([prompts.ANSWER, prompts.CHECK])}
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
             for m in ["baseline", "evidence_aware"]
             if existing.get((q["qid"], c, m), {}).get("status") != "ok"]
    print(f"Pending {len(tasks)} outputs; upper bound {sum(3 if m == 'baseline' else 6 for _, _, m in tasks)} API requests including retries.", flush=True)

    def execute(task):
        question, condition, method = task
        record = {"qid": question["qid"], "condition": condition, "method": method}
        try:
            result = run_one(client, question, condition, method)
            return {**record, "status": "ok", **result}
        except Exception as exc:
            # Error text originates from our sanitized client, not provider response bodies.
            return {**record, "status": "error", "error": str(exc)}

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for index, record in enumerate(pool.map(execute, tasks), 1):
            with destination.open("a") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"[{index}/{len(tasks)}] {record['qid']} {record['condition']} {record['method']} {record['status']}", flush=True)
    return latest_records(destination)
