"""Small DeepSeek JSON client. Keys stay in environment; requests/responses are cached."""
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from .data import digest, save_json


def load_env(path=".env"):
    if not Path(path).exists():
        return
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() in {"DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL"}:
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def validate(obj, kind, allowed_ids):
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    flag, refs = ("sufficient", "evidence_ids") if kind == "check" else ("abstain", "citations")
    if type(obj.get(flag)) is not bool:
        raise ValueError(f"{flag} must be boolean")
    ids = obj.get(refs)
    if not isinstance(ids, list) or not all(isinstance(x, str) for x in ids):
        raise ValueError(f"{refs} must be a list of strings")
    if len(ids) != len(set(ids)) or not set(ids).issubset(allowed_ids):
        raise ValueError("Duplicate or nonexistent evidence IDs")
    if kind == "check":
        if not isinstance(obj.get("reason"), str):
            raise ValueError("reason must be a string")
        if obj["sufficient"] != bool(ids):
            raise ValueError("Sufficiency and evidence IDs disagree")
    else:
        if not isinstance(obj.get("answer"), str):
            raise ValueError("answer must be a string")
        if obj["abstain"] and (obj["answer"].strip() or ids):
            raise ValueError("Abstention must have an empty answer and citations")
        if not obj["abstain"] and (not obj["answer"].strip() or not ids):
            raise ValueError("Answer requires content and citations")
    return obj


class DeepSeek:
    def __init__(self, model=None, base_url=None, cache_dir=".cache/llm"):
        load_env()
        self.key = os.environ.get("DEEPSEEK_API_KEY")
        self.model = model or os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
        self.base_url = (base_url or os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")).rstrip("/")
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def call(self, system, user, kind, allowed_ids):
        payload = {"model": self.model, "messages": [{"role": "system", "content": system},
                   {"role": "user", "content": user}], "temperature": 0, "max_tokens": 768,
                   "thinking": {"type": "disabled"}, "response_format": {"type": "json_object"}}
        cache_file = self.cache_dir / (digest([self.base_url, payload]) + ".json")
        if cache_file.exists():
            record = json.loads(cache_file.read_text())
            validate(record["output"], kind, allowed_ids)
            return {**record, "cache_hit": True}
        if not self.key:
            raise RuntimeError("Set DEEPSEEK_API_KEY in the environment or local .env; do not commit it.")
        started = time.monotonic()
        attempts = []
        for attempt in range(3):
            try:
                request = urllib.request.Request(self.base_url + "/chat/completions",
                    data=json.dumps(payload).encode(), headers={"Content-Type": "application/json",
                    "Authorization": "Bearer " + self.key})
                with urllib.request.urlopen(request, timeout=90) as response:
                    raw = json.load(response)
                attempts.append({"usage": raw.get("usage", {}), "model": raw.get("model")})
                choice = raw["choices"][0]
                if choice.get("finish_reason") != "stop":
                    raise ValueError("Incomplete model output")
                output = validate(json.loads(choice["message"]["content"]), kind, allowed_ids)
                record = {"output": output, "model": raw.get("model"), "request_id": raw.get("id"),
                          "attempts": attempts, "elapsed_seconds": time.monotonic() - started,
                          "cache_hit": False}
                save_json(cache_file, record)
                return record
            except urllib.error.HTTPError as exc:
                # Do not log response bodies or authorization headers.
                if exc.code not in {429, 500, 502, 503, 504} or attempt == 2:
                    raise RuntimeError(f"DeepSeek HTTP {exc.code}; inspect account/model configuration") from None
            except (ValueError, KeyError, IndexError, urllib.error.URLError, TimeoutError):
                if attempt == 2:
                    raise RuntimeError("Model call failed after 3 attempts (network/JSON/schema). No result scored.") from None
            time.sleep(2 ** attempt)
        raise RuntimeError("Unreachable")
