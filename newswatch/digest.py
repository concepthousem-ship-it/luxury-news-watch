"""Render the run as a Markdown digest."""
from __future__ import annotations

from datetime import datetime, timezone

from .scorer import Scored


def render(scored: list[Scored], threshold: int, scorer_name: str, stats: dict,
           token_calls: list[dict], cap: int, used_today: int) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    picks = sorted((s for s in scored if s.score >= threshold), key=lambda s: s.score, reverse=True)
    lines = [
        f"# Luxury news watch: {now}",
        "",
        f"Scorer: {scorer_name}. Fit threshold: {threshold}/100.",
        f"Feeds read: {stats['feeds_ok']} of {stats['feeds_total']}. "
        f"Items seen: {stats['items_total']}, new since last run: {stats['items_new']}, "
        f"worth a look: {len(picks)}.",
        "",
        "## Worth a look today",
        "",
    ]
    if not picks:
        lines.append("Nothing above the threshold this run.")
    for s in picks:
        it = s.item
        lines += [
            f"### {s.score}/100 · {it.title}",
            f"{it.source} · {it.published or 'no date'} · [read]({it.link})",
            "",
            f"- **Why it matters:** {s.why}",
            f"- **Post angle:** {s.angle}",
            "",
        ]
    lines += ["## Token use", ""]
    if token_calls:
        lines += ["| Stage | Model | Input | Output | Items | Tokens per item |",
                  "|---|---|---|---|---|---|"]
        for c in token_calls:
            lines.append(f"| {c['stage']} | {c['model']} | {c['input_tokens']:,} | "
                         f"{c['output_tokens']:,} | {c['items']} | {c['tokens_per_item']:,} |")
        lines.append("")
    else:
        lines.append("No model calls this run (dry run, or nothing new).")
        lines.append("")
    lines.append(f"Used today: {used_today:,} of the {cap:,} daily cap.")
    skipped = [s for s in scored if s.score < threshold]
    if skipped:
        lines += ["", f"<details><summary>{len(skipped)} items below the threshold</summary>", ""]
        for s in sorted(skipped, key=lambda s: s.score, reverse=True):
            lines.append(f"- {s.score}/100 · {s.item.source} · {s.item.title}")
        lines += ["", "</details>"]
    return "\n".join(lines) + "\n"
