"""Brand-fit scoring.

Two scorers share one interface:
- KeywordScorer: no API calls. Used by --dry-run so the pipeline can be shown without a key.
- ClaudeScorer: a cheap model screens every new item in one batched call, then a
  stronger model writes "why it matters" and a post angle only for the shortlist.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from .budget import TokenBudget
from .feeds import Item


@dataclass
class Scored:
    item: Item
    score: int
    why: str = ""
    angle: str = ""


def _brand_text(brand: dict) -> str:
    return (
        f"Brand: {brand['name']}\n"
        f"Who it is: {brand['description']}\n"
        f"Audience: {brand['audience']}\n"
        f"Cares about: {', '.join(brand['interests'])}\n"
        f"Avoid: {', '.join(brand['avoid'])}\n"
        f"Voice: {brand['voice']}"
    )


class KeywordScorer:
    """Offline stand-in: scores by weighted keyword hits. Clearly not an LLM."""

    name = "keyword (dry run)"

    def __init__(self, config: dict) -> None:
        self.weights = {k.lower(): v for k, v in config["dry_run_keywords"].items()}
        self.patterns = {k: re.compile(r"\b" + re.escape(k) + r"\b") for k in self.weights}
        self.avoid = [a.lower() for a in config["brand"]["avoid_keywords"]]

    def score(self, items: list[Item], threshold: int) -> list[Scored]:
        out = []
        for it in items:
            text = f"{it.title} {it.summary}".lower()
            hits = [k for k, pat in self.patterns.items() if pat.search(text)]
            score = min(100, sum(self.weights[k] for k in hits))
            if any(a in text for a in self.avoid):
                score = max(0, score - 40)
            s = Scored(it, score)
            if score >= threshold:
                s.why = "Keyword match: " + ", ".join(hits[:5])
                s.angle = "(Post angles are written by Claude; run without --dry-run.)"
            out.append(s)
        return out


SCREEN_SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "score": {"type": "integer"}},
                "required": ["id", "score"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["scores"],
    "additionalProperties": False,
}

BRIEF_SCHEMA = {
    "type": "object",
    "properties": {
        "briefs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "why_it_matters": {"type": "string"},
                    "post_angle": {"type": "string"},
                },
                "required": ["id", "why_it_matters", "post_angle"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["briefs"],
    "additionalProperties": False,
}


def _last_text(response) -> str:
    return next(b.text for b in reversed(response.content) if b.type == "text")


class ClaudeScorer:
    def __init__(self, config: dict, budget: TokenBudget, client=None) -> None:
        import anthropic  # imported here so --dry-run works without the package

        self.cfg = config["claude"]
        self.brand = _brand_text(config["brand"])
        self.budget = budget
        self.client = client or anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        self.screen_model = os.environ.get("NEWSWATCH_SCREEN_MODEL", self.cfg["screen_model"])
        self.brief_model = os.environ.get("NEWSWATCH_BRIEF_MODEL", self.cfg["brief_model"])
        self.name = f"Claude ({self.screen_model} screen, {self.brief_model} briefs)"

    def _call(self, stage: str, model: str, prompt: str, schema: dict, max_tokens: int,
              effort: str, item_ids: list[str]) -> dict:
        self.budget.check(max_tokens)  # never start a call the cap can't cover
        kwargs = dict(
            model=model,
            max_tokens=max_tokens,
            system="You are a news analyst for a luxury beauty creator. Reply only with the JSON asked for.",
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        )
        if self.cfg.get("refusal_fallbacks") and model.startswith(("claude-opus", "claude-sonnet", "claude-fable")):
            response = self.client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        else:
            response = self.client.messages.create(**kwargs)
        self.budget.record(stage, model, response.usage.input_tokens,
                           response.usage.output_tokens, item_ids)
        if response.stop_reason != "end_turn":
            raise RuntimeError(f"{stage}: no usable output ({response.stop_reason})")
        return json.loads(_last_text(response))

    def score(self, items: list[Item], threshold: int) -> list[Scored]:
        scored: dict[str, Scored] = {it.item_id: Scored(it, 0) for it in items}
        batch = self.cfg["screen_batch_size"]
        for start in range(0, len(items), batch):
            chunk = items[start:start + batch]
            listing = "\n".join(
                f"- id={it.item_id} | {it.source} | {it.title} | {it.summary[:220]}" for it in chunk)
            prompt = (
                f"{self.brand}\n\nScore each news item 0-100 for how useful it is to this brand "
                f"TODAY (a timely post, a trend to react to, a product or launch to cover). "
                f"Off-brand or generic news scores low.\n\nItems:\n{listing}")
            data = self._call("screen", self.screen_model, prompt, SCREEN_SCHEMA,
                              self.cfg["screen_max_tokens"], self.cfg["screen_effort"],
                              [it.item_id for it in chunk])
            for row in data["scores"]:
                if row["id"] in scored:
                    scored[row["id"]].score = max(0, min(100, int(row["score"])))

        shortlist = sorted((s for s in scored.values() if s.score >= threshold),
                           key=lambda s: s.score, reverse=True)[: self.cfg["max_briefs"]]
        if shortlist:
            listing = "\n".join(
                f"- id={s.item.item_id} | {s.item.title} | {s.item.summary[:300]}" for s in shortlist)
            prompt = (
                f"{self.brand}\n\nFor each item, write why_it_matters (one sentence, for the brand's "
                f"team) and post_angle (one sentence: the post or script idea, in the brand's voice).\n\n"
                f"Items:\n{listing}")
            data = self._call("brief", self.brief_model, prompt, BRIEF_SCHEMA,
                              self.cfg["brief_max_tokens"], self.cfg["brief_effort"],
                              [s.item.item_id for s in shortlist])
            for row in data["briefs"]:
                if row["id"] in scored:
                    scored[row["id"]].why = row["why_it_matters"]
                    scored[row["id"]].angle = row["post_angle"]
        return list(scored.values())
