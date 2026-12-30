"""Remember which items were already processed, so each run only sees new news."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class SeenStore:
    def __init__(self, path: Path, keep: int = 5000) -> None:
        self.path = path
        self.keep = keep
        self.seen: dict[str, str] = {}
        if path.exists():
            self.seen = json.loads(path.read_text(encoding="utf-8"))

    def is_new(self, item_id: str) -> bool:
        return item_id not in self.seen

    def mark(self, item_id: str) -> None:
        self.seen[item_id] = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def save(self) -> None:
        newest = sorted(self.seen.items(), key=lambda kv: kv[1])[-self.keep:]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(dict(newest), indent=1), encoding="utf-8")
