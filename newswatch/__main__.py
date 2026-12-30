"""Run one news-watch pass: fetch, dedupe, score, write the digest."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .budget import BudgetExceeded, TokenBudget
from .digest import render
from .feeds import fetch_feed, load_feed_file
from .html import render_html
from .scorer import ClaudeScorer, KeywordScorer
from .slack import post_top_picks
from .store import SeenStore


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m newswatch", description=__doc__)
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--dry-run", action="store_true",
                    help="score with keywords instead of Claude (no API key, no tokens)")
    ap.add_argument("--from-dir", help="read saved feed files (<feed key>.xml) instead of fetching")
    ap.add_argument("--state-dir", default="state")
    ap.add_argument("--out-dir", default="digests")
    ap.add_argument("--reset-seen", action="store_true", help="forget previously seen items")
    args = ap.parse_args(argv)

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    state = Path(args.state_dir)
    store_path = state / "seen.json"
    if args.reset_seen and store_path.exists():
        store_path.unlink()
    store = SeenStore(store_path)
    budget = TokenBudget(state / "token_ledger.jsonl", config["daily_token_cap"])

    items, feeds_ok = [], 0
    for feed in config["feeds"]:
        try:
            if args.from_dir:
                got = load_feed_file(Path(args.from_dir) / f"{feed['key']}.xml", feed["name"])
            else:
                got = fetch_feed(feed["url"], feed["name"])
            feeds_ok += 1
            items += got[: config["max_items_per_feed"]]
            print(f"  {feed['name']}: {len(got)} items")
        except Exception as exc:  # one bad feed shouldn't stop the run
            print(f"  {feed['name']}: skipped ({exc.__class__.__name__}: {exc})", file=sys.stderr)

    unique = {it.item_id: it for it in items}
    new = [it for it in unique.values() if store.is_new(it.item_id)]
    stats = {"feeds_ok": feeds_ok, "feeds_total": len(config["feeds"]),
             "items_total": len(unique), "items_new": len(new)}
    print(f"{len(unique)} items, {len(new)} new")

    threshold = config["fit_threshold"]
    scorer = KeywordScorer(config) if args.dry_run else ClaudeScorer(config, budget)
    stopped = ""
    try:
        scored = scorer.score(new, threshold) if new else []
    except BudgetExceeded as exc:
        scored, stopped = [], str(exc)
        print(f"Stopped: {exc}", file=sys.stderr)

    for s in scored:
        store.mark(s.item.item_id)
    store.save()

    digest = render(scored, threshold, scorer.name, stats, budget.run_calls,
                    budget.daily_cap, budget.used_today())
    if stopped:
        digest += f"\n**Run stopped early:** {stopped}\n"
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"digest {datetime.now(timezone.utc).strftime('%Y-%m-%d %H%M%S')}.md"
    path.write_text(digest, encoding="utf-8")
    page = render_html(scored, threshold, scorer.name, stats, budget.run_calls,
                       budget.daily_cap, budget.used_today(), args.dry_run)
    path.with_suffix(".html").write_text(page, encoding="utf-8")
    print(f"Digest written: {path} (and .html)")

    picks = sorted((s for s in scored if s.score >= threshold), key=lambda s: s.score, reverse=True)
    if post_top_picks(picks):
        print("Posted top picks to Slack")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
