"""Deterministic multilingual routing for common read-only reporting requests."""

import re
from .core import METRICS, Plan
from .slots import extract_slots, SOURCE_TERMS, METRIC_TERMS, PERIOD_TERMS, MONTHS
from .planner import detect


def _has_unparsed_terms(text, slots):
    """Only fast-route when every meaningful word belongs to a known slot or filler."""
    residual = text.casefold()
    known = [
        term
        for mapping in (SOURCE_TERMS, METRIC_TERMS, PERIOD_TERMS)
        for terms in mapping.values()
        for term in terms
    ] + list(MONTHS)
    for term in sorted(known, key=len, reverse=True):
        pattern = (
            r"(?<!\w)" + re.escape(term.casefold()).replace(r"\ ", r"\s+") + r"(?!\w)"
        )
        residual = re.sub(pattern, " ", residual, flags=re.IGNORECASE)
    match = slots.get("match", "")
    if match:
        residual = re.sub(
            re.escape(match.casefold()), " ", residual, flags=re.IGNORECASE
        )
    filler = (
        "show",
        "get",
        "give",
        "tell",
        "me",
        "what",
        "how",
        "much",
        "many",
        "did",
        "do",
        "does",
        "is",
        "are",
        "was",
        "were",
        "we",
        "you",
        "my",
        "our",
        "the",
        "sy",
        "se",
        "kaise",
        "kiya",
        "kia",
        "have",
        "has",
        "had",
        "can",
        "could",
        "would",
        "you",
        "see",
        "kitna",
        "kitni",
        "hua",
        "hui",
        "hai",
        "thi",
        "tha",
        "batao",
        "btao",
        "mujhe",
        "mujhy",
        "کتنی",
        "کتنا",
        "تھی",
        "ہے",
        "ہوئی",
        "بتائیں",
        "دکھائیں",
        "ਦੱਸੋ",
        "ਕਿੰਨਾ",
        "a",
        "an",
        "in",
        "on",
        "for",
        "from",
        "by",
        "of",
        "to",
        "please",
        "compare",
        "compared",
        "with",
        "against",
        "week",
        "month",
        "day",
        "days",
        "this",
        "last",
        "top",
        "highest",
        "lowest",
        "rank",
        "ranking",
        "bottom",
        "campaign",
        "campaigns",
        "app",
        "apps",
        "application",
        "applications",
        "total",
        "overall",
        "trend",
        "and",
        "ki",
        "ka",
        "ke",
        "k",
        "di",
        "da",
        "de",
        "nu",
        "is",
        "haftay",
        "pichlay",
        "pichle",
        "meri",
        "mera",
        "mere",
        "mein",
        "par",
        "کا",
        "کی",
        "کے",
        "میں",
        "پر",
        "میری",
        "میرا",
        "میرے",
        "ਦਾ",
        "ਦੀ",
        "ਦੇ",
        "ਨੂੰ",
        "ਵਿੱਚ",
        "تے",
        "کیا",
    )
    for word in filler:
        pattern = r"(?<!\w)" + re.escape(word) + r"(?!\w)"
        residual = re.sub(pattern, " ", residual, flags=re.IGNORECASE)
    return bool(re.findall(r"[^\W_]+", residual, flags=re.UNICODE))


def fast_plan(text, language="", source="", semantic=None):
    language = language or detect(text)
    q = text.casefold().strip()
    if re.search(
        r"\b(change|set|pause|enable|disable|edit|increase|decrease)\b.{0,40}\b(budget|campaign|bid|ad|ad unit)\b",
        q,
    ):
        return {"unsupported": "write"}
    # Complex qualifiers need the planner rather than a partially interpreted fast path.
    if re.search(
        r"\b(that|which|who|because|where|why|performed|performing|poorly|badly)\b", q
    ):
        return None
    slots = extract_slots(text)
    if slots["action"] == "funnel":
        # Funnels need ordered step names; only the planner may propose
        # them, and Plan validation bounds them.
        return None
    if semantic:
        slots["metric"] = semantic.get("metric") or slots["metric"]
        slots["source"] = slots["source"] or semantic.get("source", "")
    tool = source or slots["source"]
    if source and slots["source"] and slots["source"] != source:
        if not (
            source == "ga4" and slots["group"] == "campaign" and "google ads" not in q
        ):
            return None
    metric = slots["metric"]
    if (
        len(
            {
                key
                for key, words in METRIC_TERMS.items()
                if any(
                    re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", q) for t in words
                )
            }
        )
        > 1
    ):
        return None
    if (
        len(
            {
                key
                for key, words in PERIOD_TERMS.items()
                if any(
                    re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", q) for t in words
                )
            }
        )
        > 1
    ):
        return None
    if not tool:
        if metric in ("users", "events", "sessions", "key_events"):
            tool = "ga4"
        if metric in (
            "ad_requests",
            "matched_requests",
            "match_rate",
            "ecpm",
            "ad_load_latency",
        ):
            tool = "admob"
        if metric in (
            "spend",
            "clicks",
            "impressions",
            "conversions",
            "ctr",
            "conversion_rate",
            "cpc",
            "interactions",
        ):
            tool = "ads"
    if slots["period_mentioned"] and not slots["period"]:
        return Plan(tool="clarify", language=language)
    if metric == "revenue" and not tool:
        return None
    if not metric or not tool or metric not in METRICS.get(tool, ()):
        return None
    if re.search(r"\b(compare|compared|against)\b", q) and not slots["compare"]:
        return None
    if _has_unparsed_terms(text, slots):
        return None
    period = slots["period"] or "last7"
    if re.search(r"\b(this week|is haftay)\b", q):
        period = "this_week"
    group = slots["group"]
    if period == "now" and tool == "ga4":
        tool = "realtime"
    if (
        metric in ("ad_requests", "matched_requests", "match_rate", "ad_load_latency")
        and group == "total"
    ):
        group = "mediation"
    action = slots["action"]
    order = "low" if re.search(r"\b(lowest|bottom)\b", q) else "high"
    if group == "total" and action == "rank":
        group = "campaign" if tool == "ads" else "app"
    try:
        return Plan(
            tool=tool,
            metric=metric,
            period=period,
            group=group,
            action=action,
            compare=slots["compare"] or "none",
            match=slots.get("match", ""),
            order=order,
            language=language,
        )
    except ValueError:
        return None
