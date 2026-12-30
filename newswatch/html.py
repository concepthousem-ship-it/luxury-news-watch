"""Render the run as a single self-contained HTML page (easy to open and screen-share)."""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape

from .scorer import Scored

CSS = """
*{box-sizing:border-box}body{margin:0;font-family:Georgia,'Times New Roman',serif;background:#faf8f5;color:#1d1b19}
.wrap{max-width:880px;margin:0 auto;padding:40px 20px 60px}
h1{font-weight:400;font-size:34px;letter-spacing:.5px;margin:0 0 6px}
.sub{font-family:Helvetica,Arial,sans-serif;font-size:14px;color:#6b645c;margin:0 0 28px}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:34px}
.tile{background:#fff;border:1px solid #e7e1d8;padding:16px;font-family:Helvetica,Arial,sans-serif}
.tile b{display:block;font-size:26px;font-weight:600;color:#1d1b19}.tile span{font-size:12px;color:#6b645c;text-transform:uppercase;letter-spacing:1px}
h2{font-weight:400;font-size:22px;border-bottom:1px solid #d9cfc2;padding-bottom:8px;margin:34px 0 16px}
.card{background:#fff;border:1px solid #e7e1d8;padding:18px 20px;margin-bottom:12px;display:flex;gap:18px}
.score{flex:0 0 58px;width:58px;height:58px;border:1px solid #a8864f;color:#a8864f;display:flex;align-items:center;justify-content:center;font-family:Helvetica,Arial,sans-serif;font-size:20px;font-weight:600}
.card h3{margin:0 0 4px;font-size:18px;font-weight:600;line-height:1.35}.card h3 a{color:#1d1b19;text-decoration:none}
.meta{font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#8a8279;margin-bottom:10px}
.card p{margin:4px 0;font-family:Helvetica,Arial,sans-serif;font-size:14px;line-height:1.5}.card p b{color:#a8864f;font-weight:600}
table{width:100%;border-collapse:collapse;font-family:Helvetica,Arial,sans-serif;font-size:14px;background:#fff}
th,td{border:1px solid #e7e1d8;padding:8px 10px;text-align:left}th{background:#f2ede6;font-weight:600}
.note{font-family:Helvetica,Arial,sans-serif;font-size:14px;color:#6b645c;line-height:1.5}
ul.skip{font-family:Helvetica,Arial,sans-serif;font-size:13px;color:#6b645c;line-height:1.7;padding-left:18px}
@media(max-width:640px){.tiles{grid-template-columns:repeat(2,1fr)}.card{flex-direction:column;gap:10px}h1{font-size:26px}}
"""


def render_html(scored: list[Scored], threshold: int, scorer_name: str, stats: dict,
                token_calls: list[dict], cap: int, used_today: int, dry_run: bool) -> str:
    now = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    picks = sorted((s for s in scored if s.score >= threshold), key=lambda s: s.score, reverse=True)
    skipped = sorted((s for s in scored if s.score < threshold), key=lambda s: s.score, reverse=True)
    run_tokens = sum(c["input_tokens"] + c["output_tokens"] for c in token_calls)
    out = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
           f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
           f"<title>Luxury news watch</title><style>{CSS}</style></head><body><div class='wrap'>",
           "<h1>Luxury news watch</h1>",
           f"<p class='sub'>{escape(now)} · scorer: {escape(scorer_name)} · fit threshold {threshold}/100</p>",
           "<div class='tiles'>",
           f"<div class='tile'><b>{stats['feeds_ok']}/{stats['feeds_total']}</b><span>Feeds read</span></div>",
           f"<div class='tile'><b>{stats['items_new']}</b><span>New stories</span></div>",
           f"<div class='tile'><b>{len(picks)}</b><span>Worth a look</span></div>",
           f"<div class='tile'><b>{run_tokens:,}</b><span>Tokens this run</span></div>",
           "</div>", "<h2>Worth a look today</h2>"]
    if not picks:
        out.append("<p class='note'>Nothing above the threshold this run.</p>")
    for s in picks:
        it = s.item
        out.append(
            f"<div class='card'><div class='score'>{s.score}</div><div>"
            f"<h3><a href='{escape(it.link)}'>{escape(it.title)}</a></h3>"
            f"<div class='meta'>{escape(it.source)} · {escape(it.published[:10] or 'no date')}</div>"
            f"<p><b>Why it matters</b> {escape(s.why)}</p>"
            + (f"<p><b>Post angle</b> {escape(s.angle)}</p>" if s.angle and not dry_run else "")
            + "</div></div>")
    out.append("<h2>Token budget</h2>")
    if token_calls:
        out.append("<table><tr><th>Stage</th><th>Model</th><th>Input</th><th>Output</th>"
                   "<th>Items</th><th>Tokens per item</th></tr>")
        for c in token_calls:
            out.append(f"<tr><td>{c['stage']}</td><td>{escape(c['model'])}</td><td>{c['input_tokens']:,}</td>"
                       f"<td>{c['output_tokens']:,}</td><td>{c['items']}</td><td>{c['tokens_per_item']:,}</td></tr>")
        out.append("</table>")
    out.append(f"<p class='note'>Used today: {used_today:,} of the {cap:,} daily cap. "
               "The agent checks the remaining budget before every Claude call and stops the run if the cap can't cover it.</p>")
    if dry_run:
        out.append("<p class='note'>This was a dry run: stories were scored by keywords, with no Claude calls and no tokens. "
                   "In a full run, a cheap model screens every story and a stronger model writes the "
                   "why-it-matters line and a post angle for each pick.</p>")
    if skipped:
        out.append(f"<h2>Passed over ({len(skipped)})</h2><ul class='skip'>")
        out += [f"<li>{s.score} · {escape(s.item.source)} · {escape(s.item.title)}</li>" for s in skipped]
        out.append("</ul>")
    out.append("</div></body></html>")
    return "\n".join(out)
