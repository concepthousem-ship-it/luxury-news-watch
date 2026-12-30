# luxury-news-watch

A small news-monitoring agent for a luxury beauty and fashion creator. It reads beauty and fashion news feeds, keeps only what is new since the last run, has Claude judge each story against a brand profile, and writes a daily digest with a "why it matters" line and a post angle for the stories worth covering. Every model call is logged with its token count, and a daily token cap stops the run before it overspends.

## What it does

1. **Reads feeds.** RSS and Atom feeds listed in `config.json` (WWD Beauty, WWD Fashion, Allure, Fashionista to start). One broken feed is skipped, not fatal.
2. **Dedupes.** Items already processed are remembered in `state/seen.json`, so each run only looks at fresh news. Run it every few hours for same-day monitoring.
3. **Screens cheaply, writes carefully.** A fast, cheap model (Claude Haiku 5.5) scores every new item 0-100 for brand fit in batched calls. Only the shortlist above the threshold goes to the stronger model (Claude Opus 5.6), which writes one line on why it matters and one post or script angle in the brand's voice. Both models are set in `config.json` and can be overridden with `NEWSWATCH_SCREEN_MODEL` and `NEWSWATCH_BRIEF_MODEL`.
4. **Tracks token spend.** Each call is appended to `state/token_ledger.jsonl` with model, input and output tokens, number of items and tokens per item. Before any call, the agent checks that the day's remaining budget can cover it; if not, it stops and says so in the digest.
5. **Writes the digest.** A Markdown file in `digests/`, with the picks, the token table and the items it passed over. If `SLACK_WEBHOOK_URL` is set, the top picks are also posted to Slack.

## Run it

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# No key needed: keyword scoring instead of Claude, using the saved feed snapshots
python -m newswatch --dry-run --from-dir sample/feeds

# Live feeds, keyword scoring
python -m newswatch --dry-run

# Full agent with Claude
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python -m newswatch
```

Options: `--reset-seen` forgets what was already processed, `--config` points at another brand profile, `--state-dir` and `--out-dir` move the state and digests.

Tests (offline; the Claude path runs against a fake client): `python -m unittest discover -s tests -t .`

## Config

`config.json` holds the brand profile (who it is, audience, what it cares about, what to avoid, voice), the feeds, the fit threshold, the daily token cap and the model settings. Swapping the profile is how the same agent serves a different brand.

Claude Opus 5.6 needs 30-day data retention on the account; under zero data retention, set the brief model to `claude-opus-5-5`. Refusal fallbacks are switched on for the brief model (`refusal_fallbacks`), so a declined request is retried on a fallback model in the same call.

## How it maps to the AI Architect role

| Role need | In this repo |
|---|---|
| Same-day news monitoring | Scheduled runs over news feeds, with dedupe so each run is only new stories |
| Knowing what fits the brand | Brand profile in config; Claude scores fit and explains why |
| Script and post ideas | A post angle in the brand's voice for each pick |
| Keeping agent token spend in budget | Cheap model screens, expensive model only for the shortlist; per-call token ledger; hard daily cap |
| Team workflow | Markdown digest, optional Slack post |

## Where it goes next

- **Trend scanning:** add Spyglass and Instagram as sources next to the feeds (the `feeds` module returns plain `Item`s, so any source that can produce a title, link and summary plugs in).
- **Metrics loop:** pull post results from Metricool and feed them back into the brand profile, so the fit score learns which angles actually perform.
- **Scheduling:** run it from cron or a scheduled job every few hours; the dedupe store and token ledger make repeat runs safe.

## Sample

`sample/feeds/` holds snapshots of the four feeds taken on 30 December 2026 (ten items each, descriptions shortened). `sample/sample digest dry run.md` is a real dry run over them. In a dry run the "why it matters" line lists the matched keywords and there is no post angle; those come from Claude in a full run.
