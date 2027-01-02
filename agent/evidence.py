"""Anti-hallucination evidence checks, enforced in code.

Every number in a reporting answer must be traceable to the verified
evidence payload (cards, ranking, funnel, series, ranges). If an
answer contains a number that is not in the evidence, the answer is
replaced with a deterministic summary built only from evidence —
the unverified text never reaches the user or the voice.
"""

import re

_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?%?")


def _numbers_in(value):
    found = set()
    if isinstance(value, dict):
        for item in value.values():
            found |= _numbers_in(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            found |= _numbers_in(item)
    elif isinstance(value, (int, float)):
        found.add(_normalise(str(value)))
    elif isinstance(value, str):
        for match in _NUMBER.findall(value):
            found.add(_normalise(match))
    return found


def _normalise(token):
    token = token.replace(",", "").rstrip("%")
    try:
        number = float(token)
    except ValueError:
        return token
    # 146473, 146473.0 and 146,473 are the same evidence value.
    return str(int(number)) if number == int(number) else str(number)


def unverified_numbers(answer, result):
    """Numbers in `answer` that do not appear anywhere in evidence."""
    evidence = {
        key: result.get(key)
        for key in (
            "cards",
            "ranking",
            "funnel",
            "series",
            "range",
            "comparison",
            "resource",
            "id",
            "portfolio",
            "multi_tasks",
            "calculations",
            "evidence",
        )
    }
    allowed = _numbers_in(evidence)
    # Small structural numbers (step counts, "last 7 days" phrasing in
    # deterministic templates) are not figures; dates are in range.
    allowed |= {str(n) for n in range(0, 32)}
    bad = []
    for match in _NUMBER.findall(answer or ""):
        if _normalise(match) not in allowed:
            bad.append(match)
    return bad


def evidence_summary(result):
    """Deterministic fallback answer built only from evidence cards."""
    cards = result.get("cards") or []
    ranking = result.get("ranking") or []
    parts = []
    if cards:
        card = cards[0]
        parts.append(
            f"{card.get('key', 'Value').replace('_', ' ')}: {card.get('value', '—')}"
        )
        if card.get("prior") not in (None, "", "—"):
            parts.append(f"previous {card['prior']}")
        if card.get("change") not in (None, "", "—"):
            parts.append(f"change {card['change']}")
    elif ranking:
        top = ranking[0]
        parts.append(f"Top: {top.get('name', '')} · {top.get('value', '—')}")
    if result.get("range"):
        parts.append(f"Period: {result['range']}")
    return ". ".join(parts) + ("." if parts else "No verified values were returned.")


def verify_answer(result):
    """Return result with answer verified against its own evidence."""
    if not isinstance(result, dict) or not result.get("answer"):
        return result
    bad = unverified_numbers(result["answer"], result)
    result["evidence_verified"] = not bad
    if bad:
        result.setdefault("warnings", []).append(
            "Unverified figures were removed from the answer: "
            + ", ".join(sorted(set(bad))[:5])
        )
        result["answer"] = evidence_summary(result)
    return result
