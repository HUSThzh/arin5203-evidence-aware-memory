import argparse
import json
from pathlib import Path

from .data import download, load_data
from .retrieval import prepare, read_manifest


def main():
    parser = argparse.ArgumentParser(description="Evidence-aware conversational memory lab")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("download", help="Download checksum-verified LoCoMo data")
    p = sub.add_parser("prepare", help="Build local semantic retrieval and fixed conditions (no paid API)")
    p.add_argument("--split", choices=["dev", "eval"], default="eval")
    p.add_argument("--limit", type=int, default=24)
    p.add_argument("--seed", type=int, default=5203)
    p.add_argument("--top-k", type=int, default=5)
    p.add_argument("--noise", type=int, default=5)
    p.add_argument("--chunk-turns", type=int, default=2)
    p.add_argument("--out", default="data/processed/pilot.json")
    p.add_argument("--exclude-manifests", nargs="*", default=[])
    p.add_argument("--extended", action="store_true")
    p = sub.add_parser("run", help="Run REAL HKUST/DeepSeek calls; incurs API usage; resumes completed outputs")
    p.add_argument("--manifest", default="data/processed/pilot.json")
    p.add_argument("--out", default="results/hkust-pilot")
    p.add_argument("--model", default=None)
    p.add_argument("--provider", choices=["hkust", "deepseek"], default=None)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--conditions", nargs="+", default=None)
    p.add_argument("--methods", nargs="+", choices=["baseline", "evidence_aware", "reminder", "gate_only"], default=None)
    p.add_argument("--max-tokens", type=int, default=768)
    p.add_argument("--max-cost-cny", type=float, default=None)
    p.add_argument("--ledger", default=None)
    p = sub.add_parser("evaluate", help="Generate paired metrics, chart and review sheet (no API calls)")
    p.add_argument("--run", default="results/hkust-pilot")
    p = sub.add_parser("analyze", help="Paired contrasts, cluster intervals, completion and review merge")
    p.add_argument("--run", required=True)
    p.add_argument("--bootstrap", type=int, default=2000)
    p = sub.add_parser("inspect", help="Teach/debug: show one question, actual memories and both answers")
    p.add_argument("--run", default="results/hkust-pilot")
    p.add_argument("--index", type=int, default=0)
    p.add_argument("--condition", choices=["normal", "evidence_removed", "noisy"], default="normal")
    args = parser.parse_args()
    if args.command == "download":
        download()
        print("LoCoMo data downloaded and verified.")
    elif args.command == "prepare":
        excluded = {q["qid"] for path in args.exclude_manifests for q in read_manifest(path)["questions"]}
        manifest = prepare(load_data(), args.out, args.split, args.limit, args.seed, args.top_k, args.noise,
                           args.chunk_turns, excluded, args.extended)
        print(f"Saved {len(manifest['questions'])} questions to {args.out}; {manifest['manifest_id']}")
    elif args.command == "run":
        from .experiment import run
        records = run(read_manifest(args.manifest), args.out, args.model, args.workers, args.conditions, args.provider, args.methods, args.max_tokens,
                      args.max_cost_cny, args.ledger)
        errors = sum(r["status"] != "ok" for r in records.values())
        print(f"Finished: {len(records)} outputs, {errors} errors. Run evaluate next.")
        if errors:
            raise SystemExit(1)
    elif args.command == "evaluate":
        from .evaluation import evaluate
        rows = evaluate(args.run)
        print(json.dumps(rows, indent=2))
    elif args.command == "analyze":
        from .analysis import analyze
        rows = analyze(args.run, args.bootstrap)
        print(f"Saved {len(rows)} contrasts to {args.run}")
    elif args.command == "inspect":
        from .experiment import latest_records
        manifest = read_manifest(Path(args.run) / "manifest.json")
        q = manifest["questions"][args.index]
        print(f"Question {q['qid']}: {q['question']}\nGold answer (evaluation only): {q['answer']}\n")
        for chunk in q["contexts"][args.condition]:
            print(chunk["text"] + "\n")
        records = latest_records(Path(args.run) / "predictions.jsonl")
        for method in ["baseline", "evidence_aware"]:
            record = records.get((q["qid"], args.condition, method), {})
            print(method, json.dumps({k: record[k] for k in ["status", "output", "check", "error"] if k in record}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
