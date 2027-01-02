"""Resolve language and conversational references without granting model authority."""

import re
from .core import METRICS, Plan, Problem
from .planner import detect
from .router import fast_plan
from .slots import extract_slots, METRIC_TERMS, PERIOD_TERMS
from .intelligence.semantic_registry import metric_mentions

ALL = re.compile(
    r"(?i)(?<!\w)(?:(?:across|for|from|in|over)\s+)?(?:all|every|sab|tamam|saray|سب|تمام|ਸਾਰੇ)\s+(?:(?:of )?(?:my|our|connected)\s+)*(?:accounts?|publishers?|properties|اکاؤنٹس|ਖਾਤੇ)(?!\w)"
)


def resolve_entity_aliases(question, aliases):
    """Rewrite colloquial entity names to their exact catalog names.

    Deterministic and config-driven, e.g. {"voice changer":
    "voice-translator-5067c"} turns "active users in Voice Changer"
    into a question naming the exact GA4 property, so downstream
    literal-name verification still holds. Longest alias first so
    overlapping aliases resolve predictably.
    """
    text = question
    matched = []
    for alias, target in sorted(
        (aliases or {}).items(), key=lambda kv: len(kv[0]), reverse=True
    ):
        alias = str(alias).strip()
        target = str(target).strip()
        if not alias or not target:
            continue
        pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
        if re.search(pattern, text, re.I):
            text = re.sub(pattern, target, text, flags=re.I)
            matched.append((alias, target))
    return text, matched


def message(text, lang, source="Voice Agent"):
    return dict(
        type="message",
        source=source,
        answer=text,
        spokenLanguage=lang,
        range="",
        identity="",
        resource="",
        id="",
        zone="",
        currency="",
        fetched="",
        comparison="",
        cards=[],
        ranking=[],
        series=[],
        warnings=[],
        plan={},
    )


def request_plan(service, question, previous, selected, lang, resources, history=None):
    """Fast parsing is an optimization. Novel phrasing goes to local Qwen."""
    q = ALL.sub(" ", question).strip()
    slots = extract_slots(q)
    semantic = metric_mentions(q, selected, {r.source for r in resources})
    language = lang or detect(q, (previous or {}).get("language", "en"))
    if selected and any(item["source"] != selected for item in semantic):
        expected = semantic[0]["source"]
        return message(
            f"This metric belongs to {expected.upper()}, not the selected {selected.upper()} account. Switch the account picker to Auto or choose the matching source.",
            language,
        )
    if len(semantic) == 1:
        if slots["source"] and slots["source"] != semantic[0]["source"]:
            return message(
                "The named metric does not belong to the stated data source. Please check the source or metric.",
                lang or "en",
            )
        slots["metric"] = semantic[0]["metric"]
        slots["source"] = slots["source"] or semantic[0]["source"]
    if re.search(r"(?i)\b(?:how many|number of|count|total)\b.*\bcampaigns?\b|\bcampaigns?\b.*\b(?:how many|count)\b", q):
        return Plan(
            tool="ads",
            metric="campaigns",
            group="total",
            action="summary",
            period="last7",
            language=language,
        )
    # Greetings, definitions and help use a separate channel with no access to tools or account data.
    conversational = re.match(
        r"(?i)^(?:hi|hello|hey|salam|assalam(?:u| o) alaikum|thanks|thank you|سلام|ہیلو|how are you|what can you do|who are you|help)\b",
        q,
    )
    conceptual = re.match(
        r"(?i)^(?:what (?:does|is|are)|explain|define|how (?:do|can|does|to)|why (?:is|do)|tell me about)\b",
        q,
    )
    if not slots["period_mentioned"] and (
        (conversational and not slots["metric"])
        or (
            conceptual
            and not re.search(
                r"(?i)\b(my|we|our|measured yesterday|this|last|current)\b", q
            )
        )
    ):
        try:
            return message(
                service.planner.converse(q, language, history=history),
                language,
                "Local assistant · general guidance",
            )
        except Problem as exc:
            return message(str(exc), "en")
    if slots["period_ambiguous"]:
        return Plan(tool="clarify", language=language)
    if previous and not slots["metric"] and slots["period"] and not slots["source"]:
        remainder = q.casefold()
        for term in PERIOD_TERMS[slots["period"]]:
            remainder = remainder.replace(term, "")
        if not re.sub(
            r"\b(?:what|how|about|and|for|instead|then|now|aur|ka|ki|ke|please)\b|[\W_]",
            "",
            remainder,
        ):
            data = {
                **previous,
                "period": slots["period"],
                "days": 0,
                "start": "",
                "end": "",
                "language": language,
                "compare": "none",
                "compare_start": "",
                "compare_end": "",
            }
            if data["tool"] == "realtime":
                data["tool"] = "ga4"
            if data["tool"] == "ga4" and data["period"] == "now":
                data.update(tool="realtime", action="summary", group="total", match="")
            try:
                return Plan.model_validate(data)
            except ValueError:
                pass
    metric = slots["metric"]
    source = selected or slots["source"]
    possible = {r.source for r in resources if metric in METRICS[r.source]}
    if not source and len(possible) == 1:
        source = next(iter(possible))
    if not source and previous and previous["tool"] in possible and len(q.split()) <= 5:
        source = previous["tool"]
    if (
        not source
        and metric in ("revenue", "clicks", "impressions", "ctr")
        and len(possible) > 1
    ):
        return Plan(tool="clarify", language=language, metric=metric)
    if not source and metric == "revenue" and not possible:
        return Plan(tool="clarify", language=language)
    # Avoid interpreting a compound question as just its first metric.
    remaining = q.casefold()
    for term in sorted(METRIC_TERMS.get(metric, ()), key=len, reverse=True):
        remaining = remaining.replace(term, "")
    if metric and extract_slots(remaining)["metric"]:
        return message(
            "Please request one primary metric at a time. The Portfolio view shows revenue and spend side by side.",
            "en",
        )
    rolling = re.search(r"(?i)\b(?:last|past|previous)\s+([0-9]{1,3})\s+days?\b", q)
    query = q
    if rolling and not slots["period"] and 1 <= int(rolling[1]) <= 366:
        query = q[: rolling.start()] + "last 7 days" + q[rolling.end() :]
    rank = re.search(r"(?i)\b(top|bottom|highest|lowest)\s+([0-9]{1,3})\b", query)
    if rank and 1 <= int(rank[2]) <= 100:
        query = query[: rank.start()] + rank[1] + query[rank.end() :]
    p = fast_plan(query, language, source, semantic[0] if len(semantic) == 1 else None)
    if rank and isinstance(p, Plan) and p.action == "rank" and 1 <= int(rank[2]) <= 100:
        p.limit = int(rank[2])
    if (
        rolling
        and query != q
        and not slots["period"]
        and isinstance(p, Plan)
        and p.tool != "clarify"
    ):
        p = Plan.model_validate(
            {**p.model_dump(), "period": "rolling", "days": int(rolling[1])}
        )
    if isinstance(p, dict):
        return message(
            "I can read reports, but I can’t change campaigns, budgets or bids.", "en"
        )
    if p and p.tool != "clarify":
        return p
    if (
        p
        and p.tool == "clarify"
        and not re.search(
            r"\d|\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b",
            q,
            re.I,
        )
    ):
        return p
    try:
        catalog = [
            {"source": r.source, "name": r.name} for r in resources
        ]
        p = service.planner.plan(
            q, previous, source, lang, {r.source for r in resources}, catalog=catalog
        )
    except Problem as exc:
        return message(
            str(exc)
            + " Your question is still editable. Check Settings or use the report controls.",
            "en",
        )
    if p.tool == "clarify":
        return p
    if metric and p.metric != metric and not slots["match"]:
        return message(
            "I could not verify the requested metric. Please specify it separately.",
            "en",
        )
    if slots["source"] and slots["source"] != (
        "ga4" if p.tool == "realtime" else p.tool
    ):
        return message(
            "The requested source conflicts with the selected account. Choose Auto or switch accounts.",
            "en",
        )
    if (
        slots["period_mentioned"]
        and not slots["period"]
        and p.period not in ("custom", "rolling")
    ):
        return Plan(tool="clarify", language=language)
    if (
        slots["period"]
        and not slots["compare"]
        and p.compare == "none"
        and p.period != slots["period"]
    ):
        return Plan(tool="clarify", language=language)
    if slots["match"] and not p.match:
        return message(
            "I couldn't verify the filter. Use the exact app or campaign name.", "en"
        )
    return p
