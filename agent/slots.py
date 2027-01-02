"""Deterministic multilingual slot hints; never invent account or entity identifiers."""

import re
from difflib import get_close_matches

SOURCE_TERMS = {
    "ga4": ("ga4", "ga 4", "google analytics", "analytics", "ga four"),
    "admob": ("admob", "ad mob", "publisher", "mediation", "ایڈموب", "ਐਡਮੋਬ"),
    "ads": (
        "google ads",
        "google ad",
        "ad spend",
        "campaign",
        "campaigns",
        "گوگل ایڈز",
        "ਗੂਗਲ ਐਡਜ਼",
    ),
}
METRIC_TERMS = {
    "new_users": ("new users", "new user"),
    "total_users": ("total users", "total user"),
    "engaged_sessions": ("engaged sessions", "engaged session"),
    "engagement_rate": ("engagement rate",),
    "users": ("active users", "users", "active user", "صارفین", "یوزرز"),
    "sessions": ("sessions", "session", "سیشنز", "سیشن"),
    "key_events": ("key events", "key event"),
    "events": ("events", "event", "ایونٹس", "ایونٹ"),
    "conversion_rate": ("conversion rate", "cvr"),
    "cpc": ("cpc", "cost per click"),
    "interactions": ("interactions",),
    "ecpm": ("ecpm", "e-cpm"),
    "match_rate": ("match rate",),
    "matched_requests": ("matched requests",),
    "ad_requests": ("ad requests",),
    "ad_load_latency": ("ad load latency",),
    "spend": (
        "spend",
        "cost",
        "spent",
        "spending",
        "kharcha",
        "kharch",
        "kharach",
        "خرچ",
        "ਖਰਚਾ",
    ),
    "revenue": (
        "revenue",
        "earnings",
        "earn",
        "earned",
        "earning",
        "kamaya",
        "kamai",
        "income",
        "kamai",
        "آمدنی",
        "کمائی",
        "ਕਮਾਈ",
    ),
    "clicks": ("clicks", "کلکس", "ਕਲਿੱਕ"),
    "impressions": ("impressions", "اظہارات", "ਇੰਪ੍ਰੈਸ਼ਨ"),
    "conversions": ("conversions", "کنورژن", "ਕਨਵਰਜ਼ਨ"),
    "ctr": ("ctr", "click through rate", "click-through rate"),
}
PERIOD_TERMS = {
    "now": ("now", "right now", "real time", "realtime", "real-time"),
    "this_week": ("this week", "is haftay"),
    "yesterday": ("yesterday", "kal", "کل", "گزشتہ روز", "ਕੱਲ੍ਹ"),
    "today": ("today", "aaj", "آج", "ਅੱਜ"),
    "last_month": ("last month", "pichlay mahinay", "پچھلے مہینے", "ਪਿਛਲੇ ਮਹੀਨੇ"),
    "this_month": ("this month", "اس مہینے", "ਇਸ ਮਹੀਨੇ"),
    "last_week": ("last week", "pichlay haftay", "پچھلے ہفتے", "ਪਿਛਲੇ ਹਫ਼ਤੇ"),
    "last30": ("last 30 days", "گزشتہ 30 دن", "ਪਿਛਲੇ 30 ਦਿਨ"),
    "last28": ("last 28 days", "گزشتہ 28 دن", "ਪਿਛਲੇ 28 ਦਿਨ"),
    "last7": ("last 7 days", "گزشتہ 7 دن", "پچھلے سات دن", "ਪਿਛਲੇ 7 ਦਿਨ"),
}
MONTHS = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)


def _pattern(term):
    """Match a phrase as whole Unicode words, allowing flexible whitespace."""
    escaped = re.escape(term).replace(r"\ ", r"\s+")
    return r"(?<!\w)" + escaped + r"(?!\w)"


def _has_phrase(text, term):
    return re.search(_pattern(term), text, re.IGNORECASE) is not None


def _find(text, mapping):
    for key, terms in mapping.items():
        for term in sorted(terms, key=len, reverse=True):
            if _has_phrase(text, term):
                return key
    return ""


def _has_explicit_period(text):
    kal_total_context = _has_phrase(text, "کل") and any(
        _has_phrase(text, term) for term in ("total", "overall", "مجموعی")
    )
    if _find(text, PERIOD_TERMS) and not kal_total_context:
        return True
    if re.search(r"(?<!\w)last\s+\d+\s+days?(?!\w)", text, re.IGNORECASE):
        return True
    if re.search(r"(?<!\w)\d{4}-\d{2}-\d{2}(?!\w)", text):
        return True
    if any(_has_phrase(text, month) for month in MONTHS):
        return True
    return False


def extract_slots(text):
    period = _find(text, PERIOD_TERMS)
    kal_is_whole_word = _has_phrase(text, "کل")
    kal_yesterday_context = (
        re.search(r"(?<!\w)کل\s+(?:کی|کا|کے|کو)(?!\w)", text) is not None
        # Past-tense verb with کل means yesterday, not total/tomorrow:
        # "کل کتنے فعال صارفین تھے" / "آمدنی کل کتنی تھی".
        or (
            kal_is_whole_word
            and any(_has_phrase(text, x) for x in ("تھے", "تھی", "تھا"))
        )
    )
    kal_total_context = any(
        _has_phrase(text, term) for term in ("total", "overall", "مجموعی")
    )
    period_ambiguous = (
        kal_is_whole_word and not kal_yesterday_context and not kal_total_context
    )
    if period_ambiguous or (
        kal_is_whole_word and kal_total_context and not kal_yesterday_context
    ):
        period = ""
    entity = ""
    entity_match = re.search(
        r"(?i)(?:for|named|called)\s+(?:the\s+)?(campaign|app|application)\s+(.+?)"
        r"(?=\s+(?:yesterday|today|last\s+\w+|compared\s+with|week\s+over\s+week)\b|$)",
        text,
    )
    if entity_match:
        candidate = entity_match.group(2).strip(" .?!")
        if candidate and not re.match(
            r"(?i)^(that|which|who|performed|performing|doing)\b", candidate
        ):
            entity = candidate
    return {
        "source": _find(text, SOURCE_TERMS),
        "metric": _find(text, METRIC_TERMS),
        "match": entity,
        "period": period,
        "period_mentioned": _has_explicit_period(text),
        "period_ambiguous": period_ambiguous,
        "compare": "week"
        if any(
            _has_phrase(text, x)
            for x in ("compared with last week", "week over week", "مقابلہ پچھلے ہفتے")
        )
        else "",
        "action": "funnel"
        if any(
            _has_phrase(text, x)
            for x in ("funnel", "drop off", "drop-off", "dropoff", "drop from")
        )
        else "trend"
        if _has_phrase(text, "trend")
        else "rank"
        if any(
            _has_phrase(text, x) for x in ("top", "highest", "lowest", "rank", "bottom")
        )
        else "summary",
        "group": "event"
        if any(
            _has_phrase(text, x)
            for x in ("by event", "per event", "which event", "top events", "event name")
        )
        else "screen"
        if any(
            _has_phrase(text, x)
            for x in ("by screen", "per screen", "which screen", "top screens")
        )
        else "version"
        if any(
            _has_phrase(text, x)
            for x in (
                "by version",
                "per version",
                "app version",
                "latest version",
                "which version",
                "top versions",
            )
        )
        else "mediation"
        if _has_phrase(text, "mediation")
        else "campaign"
        if _has_phrase(text, "campaign") or _has_phrase(text, "campaigns")
        else (
            "app"
            if re.search(r"(?<!\w)apps?(?!\w)|(?<!\w)applications?(?!\w)", text, re.I)
            else "total"
        ),
    }


def match_account(name, candidates, cutoff=0.82):
    """Return only a unique exact or strong fuzzy candidate; ambiguous matches fail closed."""
    if not name:
        return None
    needle = name.casefold().strip()
    exact = [item for item in candidates if needle in (item.casefold(),)]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        return None
    matches = get_close_matches(
        needle, [x.casefold() for x in candidates], n=2, cutoff=cutoff
    )
    if len(matches) != 1:
        return None
    return next((x for x in candidates if x.casefold() == matches[0]), None)


def has_period_mention(text):
    """Return True for parsed, unsupported, or ambiguous explicit date language."""
    return _has_explicit_period(text)
