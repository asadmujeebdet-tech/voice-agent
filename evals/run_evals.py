"""Deterministic eval harness (no Ollama, no Google accounts needed).

Scores the parts that must never depend on the model: language
detection, slot extraction, semantic metric/source routing,
counter-question triggering, and write-request blocking. Run:

    python -m evals.run_evals

Exit code is non-zero if accuracy drops below the threshold, so CI
can gate releases on it. Add real questions to questions.json as
users ask them; never delete a failing question to raise the score.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.conversation import counter_question, resolve_entity_aliases
from agent.core import Resource
from agent.intelligence.semantic_registry import metric_mentions
from agent.planner import detect
from agent.router import fast_plan
from agent.slots import extract_slots

THRESHOLD = 0.85

RESOURCES = [
    Resource(owner="a", source="ga4", id="123", name="voice-translator-5067c",
             zone="Asia/Karachi", currency="USD"),
    Resource(owner="a", source="admob", id="pub-1234567890123456",
             name="GPS Maps", zone="Asia/Karachi", currency="USD"),
    Resource(owner="a", source="ads", id="456", name="Campaigns",
             zone="Asia/Karachi", currency="USD"),
]
ALIASES = {"voice changer": "voice-translator-5067c"}


def predict(question):
    routed, _ = resolve_entity_aliases(question, ALIASES)
    plan = fast_plan(routed)
    if isinstance(plan, dict) and plan.get("unsupported") == "write":
        return {"tool": "blocked_write"}
    if counter_question(routed, RESOURCES, ALIASES):
        return {"tool": "clarify"}
    slots = extract_slots(routed)
    semantic = metric_mentions(routed, "", {"ga4", "admob", "ads"})
    tool = slots["source"]
    metric = slots["metric"]
    if len(semantic) == 1:
        tool = tool or semantic[0]["source"]
        metric = semantic[0]["metric"] or metric
    if plan is not None and not isinstance(plan, dict):
        return {
            "tool": plan.tool,
            "metric": plan.metric,
            "period": plan.period,
            "group": plan.group,
            "action": plan.action,
        }
    if slots["action"] == "funnel":
        return {
            "tool": tool or "ga4",
            "metric": metric or "users",
            "period": slots["period"],
            "group": slots["group"] if slots["group"] in ("event", "screen") else "screen",
            "action": "funnel",
        }
    return {
        "tool": tool,
        "metric": metric,
        "period": slots["period"],
        "group": slots["group"],
    }


def main():
    questions = json.loads(
        (Path(__file__).parent / "questions.json").read_text(encoding="utf-8")
    )
    passed = 0
    failures = []
    for item in questions:
        expected = item["expected"]
        got = predict(item["question"])
        lang_ok = detect(item["question"], item["language"]) == item["language"] or item["language"] == "en"
        ok = lang_ok and all(got.get(k) == v for k, v in expected.items())
        if ok:
            passed += 1
        else:
            failures.append(
                {"question": item["question"], "expected": expected, "got": got}
            )
    total = len(questions)
    accuracy = passed / total if total else 0
    print(f"Eval: {passed}/{total} passed ({accuracy:.1%}), threshold {THRESHOLD:.0%}")
    for failure in failures:
        print("FAIL:", failure["question"])
        print("  expected:", failure["expected"])
        print("  got:     ", failure["got"])
    return 0 if accuracy >= THRESHOLD else 1


if __name__ == "__main__":
    raise SystemExit(main())
