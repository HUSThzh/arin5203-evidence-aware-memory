"""HKUST/DeepSeek JSON client. Credentials are read locally and never serialized."""
import json
import http.client
import os
import re
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path

from .data import digest, save_json
from .budget import BudgetLedger


PROJECT_ROOT = Path(__file__).resolve().parents[1]
HKUST_BASE_URL = "https://hkust.azure-api.net/hkust-genai/v1"
HKUST_MODEL = "deepseek/deepseek-v4-flash"
ENV_NAMES = {"LLM_PROVIDER", "HKUST_API_KEY", "HKUST_API_KEY_FILE", "HKUST_API_KEY_SLOT",
             "HKUST_BASE_URL", "HKUST_MODEL", "DEEPSEEK_API_KEY", "DEEPSEEK_API_KEY_FILE", "DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL"}


def load_env(path=None):
    path = Path(path) if path is not None else PROJECT_ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() in ENV_NAMES:
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def read_key_file(path, slot="primary"):
    """Accept a raw key or the portal's Primary key / Secondary key text export."""
    if slot not in {"primary", "secondary"}:
        raise ValueError("HKUST_API_KEY_SLOT must be primary or secondary")
    try:
        lines = [line.strip() for line in Path(path).read_text(encoding="utf-8-sig").splitlines()
                 if line.strip() and not line.strip().startswith("#")]
    except (OSError, UnicodeError):
        raise RuntimeError("Cannot read HKUST key file. Set HKUST_API_KEY_FILE to your local file.") from None
    valid = lambda value: re.fullmatch(r"[A-Za-z0-9._-]{16,}", value) is not None
    if len(lines) == 1 and valid(lines[0]):
        if slot != "primary":
            raise RuntimeError("A raw one-key file has no secondary slot")
        return lines[0]
    values, pending = {}, None
    for line in lines:
        label = re.fullmatch(r"(primary|secondary)\s+key\s*[:=]?\s*(.*)", line, flags=re.I)
        if label:
            if pending:
                raise RuntimeError("Malformed HKUST key file: a labeled key is missing")
            pending, inline = label.group(1).lower(), label.group(2)
            if not inline:
                continue
            line = inline
        if pending is None or not valid(line) or pending in values:
            raise RuntimeError("Malformed HKUST key file. Use a raw key or Primary key / Secondary key labels.")
        values[pending], pending = line, None
    if pending or slot not in values:
        raise RuntimeError("Requested key slot is missing from HKUST key file")
    return values[slot]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Do not forward API-key headers to a redirected host.
        return None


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


class ChatClient:
    def __init__(self, model=None, base_url=None, cache_dir=".cache/llm", provider=None, key_file=None,
                 max_tokens=768, max_cost_cny=None, ledger_path=None):
        load_env()
        if type(max_tokens) is not int or not 64 <= max_tokens <= 8192:
            raise ValueError("max_tokens must be an integer between 64 and 8192")
        self.max_tokens = max_tokens
        self.ledger = BudgetLedger(ledger_path, max_cost_cny)
        self.provider = provider or os.environ.get("LLM_PROVIDER", "hkust")
        if self.provider not in {"hkust", "deepseek"}:
            raise ValueError("LLM_PROVIDER must be hkust or deepseek")
        prefix = "HKUST" if self.provider == "hkust" else "DEEPSEEK"
        self.model = model or os.environ.get(prefix + "_MODEL") or (HKUST_MODEL if self.provider == "hkust" else "deepseek-flash")
        if max_cost_cny is not None and (self.provider != "deepseek" or self.model != "deepseek-flash"):
            raise ValueError("The CNY guard is priced only for direct DeepSeek Flash; verify rates for other models")
        self.base_url = (base_url or os.environ.get(prefix + "_BASE_URL") or
                         (HKUST_BASE_URL if self.provider == "hkust" else "https://api.deepseek.com")).rstrip("/")
        parsed = urlsplit(self.base_url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("API base URL must be HTTPS without credentials, query or fragment")
        candidate = Path(key_file or os.environ.get(prefix + "_API_KEY_FILE") or
                         ("../5203_api_key" if self.provider == "hkust" else "../DeepSeek_ApiKey.txt")).expanduser()
        self.key_file = (candidate if candidate.is_absolute() else PROJECT_ROOT / candidate).resolve()
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.opener = urllib.request.build_opener(NoRedirect())

    def parameters(self):
        params = {"temperature": 0, "max_tokens": self.max_tokens, "response_format": {"type": "json_object"}}
        if self.provider == "deepseek":
            params["thinking"] = {"type": "disabled"}
        # HKUST uses the documented compatible API, without DeepSeek-specific extras.
        return params

    def public_config(self):
        # Neither credential values nor local credential paths belong in run metadata.
        return {"provider": self.provider, "requested_model": self.model, "base_url": self.base_url,
                "request_parameters": self.parameters()}

    def _key(self):
        if self.provider == "hkust":
            return os.environ.get("HKUST_API_KEY") or read_key_file(
                self.key_file, os.environ.get("HKUST_API_KEY_SLOT", "primary"))
        key = os.environ.get("DEEPSEEK_API_KEY")
        if not key:
            try:
                key = self.key_file.read_text(encoding="utf-8-sig").strip()
            except (OSError, UnicodeError):
                raise RuntimeError("Set DEEPSEEK_API_KEY or DEEPSEEK_API_KEY_FILE locally") from None
            if not re.fullmatch(r"[A-Za-z0-9._-]{16,}", key):
                raise RuntimeError("Invalid direct-provider key file format")
        return key

    def call(self, system, user, kind, allowed_ids):
        payload = {"model": self.model, "messages": [{"role": "system", "content": system},
                   {"role": "user", "content": user}], **self.parameters()}
        cache_file = self.cache_dir / (digest([self.provider, self.base_url, payload]) + ".json")
        if cache_file.exists():
            record = json.loads(cache_file.read_text())
            validate(record["output"], kind, allowed_ids)
            return {**record, "cache_hit": True}
        key = self._key()
        headers = {"Content-Type": "application/json"}
        if self.provider == "hkust":
            headers["api-key"] = key
        else:
            headers["Authorization"] = "Bearer " + key
        started = time.monotonic()
        attempts = []
        for attempt in range(3):
            attempt_id = self.ledger.reserve(payload)
            usage, model, finish, request_id = {}, None, None, None
            error = None
            try:
                request = urllib.request.Request(self.base_url + "/chat/completions",
                    data=json.dumps(payload).encode(), headers=headers)
                with self.opener.open(request, timeout=90) as response:
                    raw = json.load(response)
                usage, model, request_id = raw.get("usage", {}), raw.get("model"), raw.get("id")
                choice = raw["choices"][0]
                finish = choice.get("finish_reason")
                attempts.append({"usage": usage, "model": model, "finish_reason": finish})
                if finish != "stop":
                    error = "incomplete_output"
                    raise ValueError("Incomplete model output")
                output = validate(json.loads(choice["message"]["content"]), kind, allowed_ids)
                record = {"output": output, "model": model, "request_id": request_id,
                          "attempts": attempts, "elapsed_seconds": time.monotonic() - started,
                          "cache_hit": False}
                save_json(cache_file, record)
                return record
            except urllib.error.HTTPError as exc:
                error = "http_" + str(exc.code)
                if exc.code not in {429, 500, 502, 503, 504} or attempt == 2:
                    raise RuntimeError(f"{self.provider} HTTP {exc.code}; inspect account/model configuration") from None
                try:
                    delay = min(60, max(2 ** attempt, float(exc.headers.get("Retry-After", 0))))
                except (ValueError, TypeError, AttributeError):
                    delay = 2 ** attempt
                time.sleep(delay)
                continue
            except (ValueError, KeyError, IndexError, TypeError, urllib.error.URLError,
                    TimeoutError, ConnectionError, http.client.HTTPException) as exc:
                error = error or ("invalid_json" if isinstance(exc, json.JSONDecodeError) else
                         "schema_error" if isinstance(exc, (ValueError, KeyError, IndexError, TypeError)) else
                         "network_error")
                if attempt == 2:
                    raise RuntimeError(f"Model call failed after 3 attempts ({error}). No result scored.") from None
            finally:
                self.ledger.settle(attempt_id, usage, provider=self.provider,
                    model=model, requested_model=self.model, request_id=request_id,
                    finish_reason=finish, error=error, stage=kind)
            time.sleep(2 ** attempt)
        raise RuntimeError("Unreachable")
