"""Pinned data, conversation-level splits and reproducible question selection."""
import hashlib
import json
import random
import re
import tempfile
import urllib.request
from pathlib import Path

REVISION = "3eb6f2c585f5e1699204e3c3bdf7adc5c28cb376"
DATA_SHA256 = "79fa87e90f04081343b8c8debecb80a9a6842b76a7aa537dc9fdf651ea698ff4"
CATEGORIES = {1: "multi-hop", 2: "temporal", 3: "open-domain", 4: "single-hop", 5: "adversarial"}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Distinct temporary names avoid colliding concurrent cache writes.
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False) as handle:
        temp = Path(handle.name)
        handle.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def download(root="data/raw"):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for source, name in [("data/locomo10.json", "locomo10.json"), ("LICENSE.txt", "LOCOMO_LICENSE.txt")]:
        url = f"https://raw.githubusercontent.com/snap-research/locomo/{REVISION}/{source}"
        content = urllib.request.urlopen(url, timeout=60).read()
        if name == "locomo10.json" and hashlib.sha256(content).hexdigest() != DATA_SHA256:
            raise ValueError("LoCoMo data checksum mismatch")
        (root / name).write_bytes(content)
    save_json(root / "source.json", {"revision": REVISION, "sha256": DATA_SHA256,
                                   "url": f"https://github.com/snap-research/locomo/tree/{REVISION}"})


def load_data(path="data/raw/locomo10.json"):
    content = Path(path).read_bytes()
    if hashlib.sha256(content).hexdigest() != DATA_SHA256:
        raise ValueError("Expected the pinned official dataset. Run: python -m memorylab download")
    return json.loads(content)


def chunks(sample, chunk_turns=2):
    """Non-overlapping within-session chunks. IDs map back to original dialogue turns."""
    if chunk_turns < 1:
        raise ValueError("chunk_turns must be positive")
    conversation = sample["conversation"]
    sessions = sorted((k for k in conversation if re.fullmatch(r"session_\d+", k)),
                      key=lambda k: int(k.split("_")[-1]))
    result = []
    for session in sessions:
        date = conversation.get(session + "_date_time", "unknown")
        turns = conversation[session]
        for offset in range(0, len(turns), chunk_turns):
            group = turns[offset:offset + chunk_turns]
            result.append({"id": f"{session}:{offset // chunk_turns}",
                           "dia_ids": [turn["dia_id"] for turn in group],
                           "text": f"Session date: {date}\n" + "\n".join(
                               f"[{turn['dia_id']}] {turn['speaker']}: {turn['text']}" for turn in group)})
    return result


def select_questions(data, split="eval", limit=30, seed=5203, exclude_qids=None):
    """Exclude open-domain/adversarial for this pilot; balance eligible categories."""
    excluded = set(exclude_qids or [])
    if split not in {"dev", "eval"}:
        raise ValueError("split must be dev or eval")
    if limit < 1:
        raise ValueError("limit must be positive")
    ids = sorted(sample["sample_id"] for sample in data)
    random.Random(seed).shuffle(ids)
    allowed = set(ids[:2] if split == "dev" else ids[2:])
    buckets = {category: [] for category in [1, 2, 4]}
    rejected = {"missing_or_invalid_evidence": 0, "missing_answer": 0}
    for sample in data:
        if sample["sample_id"] not in allowed:
            continue
        valid_ids = {d for c in chunks(sample) for d in c["dia_ids"]}
        for index, qa in enumerate(sample["qa"]):
            if f"{sample['sample_id']}:{index}" in excluded:
                continue
            if qa["category"] not in buckets:
                continue
            if not qa.get("evidence") or not set(qa["evidence"]).issubset(valid_ids):
                rejected["missing_or_invalid_evidence"] += 1
                continue
            if "answer" not in qa:
                rejected["missing_answer"] += 1
                continue
            buckets[qa["category"]].append({"qid": f"{sample['sample_id']}:{index}",
                "sample_id": sample["sample_id"], "question": qa["question"],
                "answer": str(qa["answer"]), "category": qa["category"], "evidence": qa["evidence"]})
    rng = random.Random(seed)
    for bucket in buckets.values():
        rng.shuffle(bucket)
    selected = []
    while len(selected) < limit and any(buckets.values()):
        for bucket in buckets.values():
            if bucket and len(selected) < limit:
                selected.append(bucket.pop())
    return selected, {"split": split, "seed": seed, "conversation_ids": sorted(allowed),
                      "rejected": rejected, "selected": len(selected), "categories": CATEGORIES,
                      "excluded_qids": sorted(excluded)}
