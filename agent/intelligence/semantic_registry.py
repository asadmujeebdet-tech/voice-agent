"""Canonical business-language mappings for supported reporting metrics.

The registry is deliberately deterministic: the model may suggest an interpretation,
but only these source/metric pairs can reach a reporting reader.
"""
import re

from ..core import METRICS

# Each canonical metric maps to source-specific language. Generic words such as
# "revenue" remain ambiguous until a source is stated or selected by the user.
SEMANTICS = {
    ("ga4", "new_users"): ("new users", "new user"),
    ("ga4", "total_users"): ("total users", "total user"),
    ("ga4", "engaged_sessions"): ("engaged sessions", "engaged session"),
    ("ga4", "engagement_rate"): ("engagement rate",),
    ("ga4", "users"): ("active users", "active user", "users", "user count", "audience", "فعال صارفین", "صارفین"),
    ("ga4", "events"): ("events", "event count", "event volume"),
    ("ga4", "sessions"): ("sessions", "session count", "visits", "سیشنز", "سیشن"),
    ("ga4", "key_events"): ("key events", "key event", "conversions in analytics", "conversions"),
    ("ga4", "revenue"): ("ga4 revenue", "analytics revenue", "total revenue", "revenue"),
    ("ads", "spend"): ("google ads spend", "ad spend", "advertising cost", "campaign spend", "spending", "spend", "cost", "kharcha", "kharch", "kharach", "خرچ", "ਖਰਚਾ"),
    ("ads", "clicks"): ("google ads clicks", "clicks"),
    ("ads", "impressions"): ("google ads impressions", "impressions"),
    ("ads", "ctr"): ("google ads ctr", "click through rate", "click-through rate", "ctr"),
    ("ads", "cpc"): ("cost per click", "average cpc", "cpc"),
    ("ads", "conversions"): ("google ads conversions", "ad conversions", "conversions"),
    ("ads", "conversion_rate"): ("conversion rate", "conversion rate"),
    ("ads", "interactions"): ("ad interactions", "interactions"),
    ("admob", "revenue"): ("admob estimated earnings", "admob earnings", "admob revenue", "publisher earnings", "ad earnings", "earnings", "earning", "kamai", "kamaya", "income", "آمدنی", "کمائی", "کمایٔی", "ਕਮਾਈ", "revenue"),
    ("admob", "clicks"): ("admob clicks", "publisher clicks", "clicks"),
    ("admob", "impressions"): ("admob impressions", "impressions"),
    ("admob", "ctr"): ("admob ctr", "ctr", "click through rate", "click-through rate"),
    ("admob", "ad_requests"): ("ad requests", "requests"),
    ("admob", "matched_requests"): ("matched requests",),
    ("admob", "match_rate"): ("match rate",),
    ("admob", "impression_ctr"): ("impression ctr",),
    ("admob", "ecpm"): ("ecpm", "e-cpm", "effective cpm"),
    ("admob", "ad_load_latency"): ("ad load latency", "ad loading time"),
}

SOURCE_TERMS = {
    "ga4": ("ga4", "ga 4", "google analytics", "analytics"),
    "ads": ("google ads", "google advertising", "ad campaigns"),
    "admob": ("admob", "ad mob", "publisher", "mediation"),
}


def _pattern(term):
    return r"(?<![\w])" + re.escape(term).replace(r"\ ", r"\s+") + r"(?![\w])"


def source_mentions(text):
    q = str(text).casefold()
    found = set()
    for source, terms in SOURCE_TERMS.items():
        if any(re.search(_pattern(term), q, re.I) for term in terms):
            found.add(source)
    return found


def _nearest_source(q, start, end):
    positions = []
    for source, terms in SOURCE_TERMS.items():
        for term in terms:
            for match in re.finditer(_pattern(term), q, re.I):
                distance = max(0, start - match.end(), match.start() - end)
                positions.append((distance, source))
    if not positions:
        return ""
    positions.sort()
    return positions[0][1] if positions[0][0] <= 60 else ""


def _unique_available_source(metric, available_sources):
    candidates = {
        source for source, name in SEMANTICS
        if name == metric and available_sources and source in available_sources
    }
    return next(iter(candidates)) if len(candidates) == 1 else ""


def metric_mentions(text, source_hint="", available_sources=None):
    """Return unique source/metric candidates explicitly grounded in the wording."""
    q = str(text).casefold()
    found = []
    for (source, metric), aliases in SEMANTICS.items():
        if metric not in METRICS.get(source, ()):
            continue
        matched = [term for term in aliases if re.search(_pattern(term), q, re.I)]
        if not matched:
            continue
        # Do not interpret a component word as a second metric when it is part
        # of a more specific phrase, e.g. "key events" or "cost per click".
        other_aliases = [
            alias
            for (other_source, other_metric), other_terms in SEMANTICS.items()
            if other_source == source and other_metric != metric
            for alias in other_terms
        ]
        matched = [
            term for term in matched
            if not any(
                len(alias) > len(term)
                and term in alias
                and re.search(_pattern(alias), q, re.I)
                for alias in other_aliases
            )
        ]
        if not matched:
            continue
        # Source-specific aliases are safe. Generic aliases require nearby source
        # context; otherwise the caller must clarify.
        generic = {"revenue", "total revenue", "earnings", "earning", "income", "kamai", "kamaya", "آمدنی", "کمائی", "کمایٔی", "ਕਮਾਈ", "clicks", "impressions", "ctr", "click through rate", "click-through rate", "conversions", "interactions", "spend", "spending", "cost"}
        explicit_alias = any(term not in generic for term in matched)
        grounded_here = any(
            (
                _nearest_source(q, match.start(), match.end())
                or source_hint
                or _unique_available_source(metric, available_sources)
            ) == source
            for term in matched
            if term in generic
            for match in re.finditer(_pattern(term), q, re.I)
        )
        if explicit_alias or grounded_here:
            found.append({"source": source, "metric": metric, "term": max(matched, key=len)})
    unique = {}
    for item in found:
        unique[(item["source"], item["metric"])] = item
    return list(unique.values())


def infer_source_hint(text, available_sources):
    """Infer a source only when every named metric has exactly one shared source."""
    q = str(text).casefold()
    if len(source_mentions(q)) > 1:
        return ""
    mentioned = set()
    for (source, metric), aliases in SEMANTICS.items():
        matches = [term for term in aliases if re.search(_pattern(term), q, re.I)]
        if not matches:
            continue
        other_aliases = [
            alias
            for (other_source, other_metric), other_terms in SEMANTICS.items()
            if other_source == source and other_metric != metric
            for alias in other_terms
        ]
        if any(
            not any(
                len(alias) > len(term)
                and term in alias
                and re.search(_pattern(alias), q, re.I)
                for alias in other_aliases
            )
            for term in matches
        ):
            mentioned.add(metric)
    if not mentioned:
        return ""
    candidates = set(available_sources)
    for metric in mentioned:
        supports = {source for source, name in SEMANTICS if name == metric}
        candidates &= supports
    return next(iter(candidates)) if len(candidates) == 1 else ""


def is_compound_question(text, source_hint="", available_sources=None):
    """Only route clear multi-task language to the multi-task planner."""
    mentions = metric_mentions(text, source_hint, available_sources)
    if len(mentions) >= 2:
        return True
    q = str(text).casefold()
    cross_source = len(source_mentions(q)) >= 2
    compare = any(word in q for word in ("compare", "versus", " vs ", "against", "موازنہ", "مقابلہ"))
    return cross_source and compare and len(mentions) >= 1


def validate_request_semantics(text, tasks, source_hint="", context=None, available_sources=None):
    """Reject model plans that omit or contradict explicitly named source/metric pairs."""
    grounded = {(x["source"], x["metric"]) for x in metric_mentions(text, source_hint, available_sources)}
    planned = {
        ("ga4" if task.plan.tool == "realtime" else task.plan.tool, task.plan.metric)
        for task in tasks
    }
    previous = set()
    if isinstance(context, dict):
        for item in context.get("tasks", []):
            old_plan = item.get("plan", {})
            if old_plan.get("tool") and old_plan.get("metric"):
                old_source = "ga4" if old_plan["tool"] == "realtime" else old_plan["tool"]
                previous.add((old_source, old_plan["metric"]))
    missing = grounded - planned
    extra = planned - grounded - previous
    if missing:
        raise ValueError("The structured plan omitted an explicitly requested metric.")
    if context and not grounded and previous - planned:
        raise ValueError("The follow-up dropped tasks from the previous analytics request.")
    if extra:
        raise ValueError("The structured plan added a metric not grounded in the question or prior request.")
    for source, metric in planned:
        if metric not in METRICS.get(source, ()):
            raise ValueError("Unsupported source/metric combination.")
    return True
