"""Daily token budget: every Claude call is logged, and the run stops at the cap."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class BudgetExceeded(RuntimeError):
    pass


class TokenBudget:
    def __init__(self, ledger_path: Path, daily_cap: int) -> None:
        self.ledger_path = ledger_path
        self.daily_cap = daily_cap
        self.today = datetime.now(timezone.utc).date().isoformat()
        self.run_calls: list[dict] = []

    def _entries(self) -> list[dict]:
        if not self.ledger_path.exists():
            return []
        with self.ledger_path.open(encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def used_today(self) -> int:
        return sum(e["input_tokens"] + e["output_tokens"]
                   for e in self._entries() if e["date"] == self.today)

    def remaining(self) -> int:
        return max(0, self.daily_cap - self.used_today())

    def check(self, needed: int = 1) -> None:
        if self.remaining() < needed:
            raise BudgetExceeded(
                f"Daily token cap reached: {self.used_today():,} of {self.daily_cap:,} used today")

    def record(self, stage: str, model: str, input_tokens: int, output_tokens: int,
               item_ids: list[str]) -> dict:
        entry = {
            "date": self.today,
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "stage": stage,
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "items": len(item_ids),
            # Batched calls: tokens are split evenly across the items in the batch.
            "tokens_per_item": round((input_tokens + output_tokens) / max(1, len(item_ids)), 1),
        }
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with self.ledger_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
        self.run_calls.append(entry)
        return entry

    def run_total(self) -> int:
        return sum(e["input_tokens"] + e["output_tokens"] for e in self.run_calls)
