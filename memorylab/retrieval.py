"""Fixed local dense retrieval; gold evidence is used only for evaluation/interventions."""
import json
import random
from pathlib import Path

from .data import REVISION, DATA_SHA256, chunks, digest, save_json, select_questions

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"


def make_conditions(ranked, gold, k, noise, seed):
    normal = ranked[:k]
    # Fill to k from the SAME ranked list after removing gold-containing chunks.
    removed = [c for c in ranked if not set(c["dia_ids"]) & set(gold)][:k]
    pool = [c for c in ranked[k:] if not set(c["dia_ids"]) & set(gold)]
    rng = random.Random(seed)
    added = rng.sample(pool, min(noise, len(pool)))
    noisy = list(normal) + added
    rng.shuffle(noisy)
    return {"normal": normal, "evidence_removed": removed, "noisy": noisy}


def evidence_recall(context, gold):
    found = {d for c in context for d in c["dia_ids"]}
    return len(set(gold) & found) / len(set(gold)) if gold else None


def prepare(data, output, split="eval", limit=30, seed=5203, k=5, noise=5, chunk_turns=2, exclude_qids=None, extended=False):
    if k < 1 or noise < 0:
        raise ValueError("k must be positive and noise nonnegative")
    import numpy as np
    from sentence_transformers import SentenceTransformer

    selected, selection = select_questions(data, split, limit, seed, exclude_qids)
    model = SentenceTransformer(MODEL, revision=MODEL_REVISION, device="cpu")
    lookup = {sample["sample_id"]: sample for sample in data}
    cache = Path(".cache/embeddings")
    cache.mkdir(parents=True, exist_ok=True)
    questions = []
    for sid in sorted({q["sample_id"] for q in selected}):
        memories = chunks(lookup[sid], chunk_turns)
        texts = [c["text"] for c in memories]
        cache_file = cache / (digest([MODEL, MODEL_REVISION, texts]) + ".npy")
        if cache_file.exists():
            vectors = np.load(cache_file, allow_pickle=False)
        else:
            vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            np.save(cache_file, vectors, allow_pickle=False)
        subset = [q for q in selected if q["sample_id"] == sid]
        query_vectors = model.encode([q["question"] for q in subset], normalize_embeddings=True)
        for question, query_vector in zip(subset, query_vectors):
            scores = vectors @ query_vector
            order = np.argsort(-scores, kind="stable")
            ranked = [{**memories[int(i)], "score": float(scores[i])} for i in order]
            contexts = make_conditions(ranked, question["evidence"], k, noise, f"{seed}:{question['qid']}")
            if extended:
                # Preserve baseline order; use a single nested distractor sample.
                pool = [c for c in ranked[k:] if not set(c["dia_ids"]) & set(question["evidence"])]
                added = random.Random(f"{seed}:{question['qid']}:append").sample(pool, min(10, len(pool)))
                contexts.update({"k3": ranked[:3], "k10": ranked[:10],
                                 "noise2": ranked[:k] + added[:2],
                                 "noise5": ranked[:k] + added[:5],
                                 "noise10": ranked[:k] + added[:10]})
            questions.append({**question, "contexts": contexts,
                "retrieval_recall": {name: evidence_recall(ctx, question["evidence"])
                                     for name, ctx in contexts.items()}})
        print(f"Prepared {sid}: {len(memories)} chunks, {len(subset)} questions", flush=True)
    manifest = {"schema_version": 1, "dataset_revision": REVISION, "dataset_sha256": DATA_SHA256,
                "embedding_model": MODEL, "embedding_revision": MODEL_REVISION,
                "chunk_turns": chunk_turns, "top_k": k, "noise_chunks": noise,
                "selection": selection, "questions": questions, "extended_conditions": extended,
                "warning": "Evidence removal/noise exclusion use annotated IDs, not exhaustive semantic labels. Human review required."}
    manifest["manifest_id"] = digest(manifest)
    save_json(output, manifest)
    return manifest


def read_manifest(path):
    manifest = json.loads(Path(path).read_text())
    body = {k: v for k, v in manifest.items() if k != "manifest_id"}
    if digest(body) != manifest["manifest_id"]:
        raise ValueError("Manifest checksum mismatch; regenerate rather than modifying prepared contexts")
    return manifest
