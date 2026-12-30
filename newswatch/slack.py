"""Optional: post the top picks to Slack. Does nothing unless SLACK_WEBHOOK_URL is set."""
from __future__ import annotations

import json
import os
import urllib.request

from .scorer import Scored


def post_top_picks(picks: list[Scored], limit: int = 5) -> bool:
    url = os.environ.get("SLACK_WEBHOOK_URL")
    if not url or not picks:
        return False
    lines = [f"*{s.score}/100* <{s.item.link}|{s.item.title}>\n{s.angle}" for s in picks[:limit]]
    body = json.dumps({"text": "Luxury news watch:\n\n" + "\n\n".join(lines)}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15):
        return True
