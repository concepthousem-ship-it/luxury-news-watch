# luxury-news-watch

A small news-monitoring agent for a luxury beauty and fashion creator. It reads beauty and fashion news feeds, keeps only what is new since the last run, has Claude judge each story against a brand profile, and writes a daily digest with a "why it matters" line and a post angle for the stories worth covering. Every model call is logged with its token count, and a daily token cap stops the run before it overspends.

## Today's run (30 Dec 2026)

40 new stories from WWD Beauty, WWD Fashion, Allure and Fashionista; 9 above the brand-fit threshold of 60. This run used dry-run mode (keyword scoring, no Claude calls, 0 tokens). Full output: [sample/sample digest dry run.md](sample/sample%20digest%20dry%20run.md), or open [sample/sample digest dry run.html](sample/sample%20digest%20dry%20run.html) in a browser.

| Fit | Story | Source |
|---|---|---|
| 90 | Dr. Idriss Skincare Is Entering the Retinol Game at Sephora | WWD Beauty |
| 80 | Y2K Golden Globes Beauty Looks Worth Revisiting | WWD Beauty |
| 80 | Step Into Perfumer Henry Jacques' New Store in Milan | WWD Beauty |
| 75 | Beauty's Got Milk: Lactose-Inspired Launches by Haus Labs, E.l.f. Skin and More | WWD Beauty |
| 75 | How Do Small Beauty Brands Compete in Live Selling? | Fashionista |
| 70 | Isabel Marant Parts Ways With Artistic Director Kim Bekker | WWD Fashion |
| 65 | Drake's Better World Fragrance House Partners with Candlelight Concerts | WWD Beauty |
| 65 | The Top Perfume Trends of 2027 Are Going Places | Allure |
| 60 | Saltyface Enters Ulta Beauty Nationwide | WWD Beauty |

Passed over (examples): job listings, salary stories, skiwear, archive pieces. In a full run, Claude writes the why-it-matters line and a post angle for each pick, and the token table shows each call's spend.

## What it does

1. **Reads feeds.** RSS and Atom feeds listed in `config.json` (WWD Beauty, WWD Fashion, Allure, Fashionista to start). One broken feed is skipped, not fatal.
2. **Dedupes.** Items already processed are remembered in `state/seen.json`, so each run only looks at fresh news. Run it every few hours for same-day monitoring.
3. **Screens cheaply, writes carefully.** A fast, cheap model (Claude Haiku 5.5) scores every new item 0-100 for brand fit in batched calls. Only the shortlist above the threshold goes to the stronger model (Claude Opus 5.6), which writes one line on why it matters and one post or script angle in the brand's voice. Both models are set in `config.json` and can be overridden with `NEWSWATCH_SCREEN_MODEL` and `NEWSWATCH_BRIEF_MODEL`.
4. **Tracks token spend.** Each call is appended to `state/token_ledger.jsonl` with model, input and output tokens, number of items and tokens per item. Before any call, the agent checks that the day's remaining budget can cover it; if not, it stops and says so in the digest.
5. **Writes the digest.** A Markdown file and a matching HTML page in `digests/`, with the picks, the token table and the items it passed over. If `SLACK_WEBHOOK_URL` is set, the top picks are also posted to Slack.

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

`sample/feeds/` holds snapshots of the four feeds taken on 30 December 2026 (ten items each, descriptions shortened). `sample/sample digest dry run.md` and `.html` are a real dry run over them. In a dry run the "why it matters" line lists the matched keywords and there is no post angle; those come from Claude in a full run.
