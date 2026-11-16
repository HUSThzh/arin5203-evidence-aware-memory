"""Conservative local spend guard; all unknown-outcome requests retain their reserve.

Prices are explicit CNY/million-token inputs, not a claim about the provider's bill.
A shared ledger supports sequential resumed runs and threads in one process. Do not
run two independent processes against one budget ledger at the same time.
"""
import json
import math
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


class BudgetExceeded(RuntimeError):
    pass


class BudgetLedger:
    def __init__(self, path=None, max_cny=None, input_rate=2.0, output_rate=8.0):
        if max_cny is not None and (not math.isfinite(max_cny) or max_cny <= 0):
            raise ValueError("Budget must be a finite positive CNY amount")
        if any(not math.isfinite(x) or x <= 0 for x in [input_rate, output_rate]):
            raise ValueError("Token prices must be finite positive numbers")
        if max_cny is not None and path is None:
            raise ValueError("A persistent ledger is required for a spending limit")
        self.path = Path(path) if path else None
        self.max_cny, self.input_rate, self.output_rate = max_cny, input_rate, output_rate
        self.lock = threading.Lock()
        self.charges = {}
        if self.path and self.path.exists():
            for line in self.path.read_text().splitlines():
                event = json.loads(line)
                self.charges[event['attempt_id']] = event['charged_cny']

    def _append(self, event):
        self.charges[event['attempt_id']] = event['charged_cny']
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open('a') as handle:
                handle.write(json.dumps({**event, 'reference_input_cny_per_million': self.input_rate,
                                        'reference_output_cny_per_million': self.output_rate, 'time_utc': datetime.now(timezone.utc).isoformat()}) + '\n')

    @property
    def spent_cny(self):
        return sum(self.charges.values())

    def reserve(self, payload):
        # UTF-8 bytes are deliberately much more conservative than English char/4.
        # Extra space covers chat framing; no tool/vision inputs are used here.
        upper_input = len(json.dumps(payload['messages'], ensure_ascii=False).encode()) + 256
        reserve = (upper_input * self.input_rate + payload['max_tokens'] * self.output_rate) / 1e6
        with self.lock:
            if self.max_cny is not None and self.spent_cny + reserve > self.max_cny:
                raise BudgetExceeded('Local CNY budget reached; no further request sent')
            attempt_id = uuid.uuid4().hex
            self._append({'event': 'reserved', 'attempt_id': attempt_id,
                          'charged_cny': reserve, 'input_token_reserve': upper_input,
                          'output_token_reserve': payload['max_tokens']})
        return attempt_id

    def settle(self, attempt_id, usage, **metadata):
        # Use full input price even for provider cache hits, so this overestimates cost.
        with self.lock:
            known = (isinstance(usage, dict) and all(type(usage.get(k)) is int and usage[k] >= 0
                     for k in ['prompt_tokens', 'completion_tokens']))
            charge = ((usage['prompt_tokens'] * self.input_rate + usage['completion_tokens'] * self.output_rate) / 1e6
                      if known else self.charges[attempt_id])
            self._append({'event': 'settled', 'attempt_id': attempt_id, 'charged_cny': charge,
                          'usage': usage or {}, 'usage_known': known, **metadata})
