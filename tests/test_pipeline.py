"""Offline tests. The Claude path is exercised with a fake client (no API key, no tokens)."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from newswatch.budget import BudgetExceeded, TokenBudget
from newswatch.feeds import load_feed_file
from newswatch.scorer import ClaudeScorer, KeywordScorer

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


class FakeMessages:
    """Answers like the Messages API: a screen call gets scores, a brief call gets briefs."""

    def __init__(self, log):
        self.log = log

    def create(self, **kw):
        self.log.append(kw)
        prompt = kw["messages"][0]["content"]
        ids = [line.split("id=")[1].split(" ")[0] for line in prompt.splitlines() if "id=" in line]
        if "why_it_matters" in prompt:
            body = {"briefs": [{"id": i, "why_it_matters": "w", "post_angle": "a"} for i in ids]}
        else:
            body = {"scores": [{"id": i, "score": 90 if n % 4 == 0 else 20} for n, i in enumerate(ids)]}
        return SimpleNamespace(
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=1000, output_tokens=200),
            content=[SimpleNamespace(type="thinking", thinking=""),
                     SimpleNamespace(type="text", text=json.dumps(body))])


class FakeClient:
    def __init__(self):
        self.log = []
        self.messages = FakeMessages(self.log)
        self.beta = SimpleNamespace(messages=FakeMessages(self.log))


def items():
    return [i for f in CONFIG["feeds"] for i in load_feed_file(ROOT / "sample/feeds" / f"{f['key']}.xml", f["name"])]


class Tests(unittest.TestCase):
    def test_feeds_parse(self):
        got = items()
        self.assertEqual(len(got), 40)
        self.assertTrue(all(i.title and i.link.startswith("https://") for i in got))

    def test_keyword_scorer(self):
        scored = KeywordScorer(CONFIG).score(items(), CONFIG["fit_threshold"])
        jobs = [s for s in scored if "is hiring" in s.item.title.lower()]
        self.assertTrue(all(s.score < CONFIG["fit_threshold"] for s in jobs))

    def test_claude_path_with_fake_client(self):
        with tempfile.TemporaryDirectory() as tmp:
            budget = TokenBudget(Path(tmp) / "ledger.jsonl", 100000)
            client = FakeClient()
            scored = ClaudeScorer(CONFIG, budget, client=client).score(items(), 60)
            stages = [c["stage"] for c in budget.run_calls]
            self.assertEqual(stages, ["screen", "screen", "brief"])  # 40 items, batches of 25
            self.assertEqual(client.log[0]["model"], "claude-haiku-5-5")
            self.assertEqual(client.log[2]["model"], "claude-opus-5-6")
            briefed = [s for s in scored if s.angle]
            self.assertEqual(len(briefed), 8)  # capped by max_briefs
            self.assertEqual(budget.used_today(), 3 * 1200)

    def test_budget_cap_stops_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            budget = TokenBudget(Path(tmp) / "ledger.jsonl", 5000)  # less than one screen call allows
            with self.assertRaises(BudgetExceeded):
                ClaudeScorer(CONFIG, budget, client=FakeClient()).score(items(), 60)


if __name__ == "__main__":
    unittest.main()
