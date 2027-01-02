"""Safe deterministic calculations over verified evidence only."""
from decimal import Decimal, InvalidOperation


def _decimal(value):
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def same_metric_change(evidence):
    """Calculate change only for one source/metric/currency and exact numeric values."""
    if len(evidence) != 1:
        return None
    item = evidence[0]
    if item.status != "complete" or not item.prior_value:
        return None
    current = _decimal(item.value)
    prior = _decimal(item.prior_value)
    if current is None or prior is None or prior == 0:
        return None
    delta = current - prior
    return {
        "source": item.source,
        "metric": item.metric,
        "currency": item.currency,
        "delta": str(delta),
        "percent_change": str((delta / abs(prior)) * Decimal("100")),
    }


def cross_source_financial_difference(evidence):
    """Never subtract unlike financial definitions; return a reason instead."""
    financial = [x for x in evidence if x.metric in ("revenue", "spend")]
    if len(financial) < 2:
        return None
    definitions = {(x.source, x.metric) for x in financial}
    currencies = {x.currency for x in financial}
    if len(definitions) > 1:
        return {
            "available": False,
            "reason": "GA4 revenue, AdMob estimated earnings and Google Ads cost are different measures and must remain separate.",
        }
    if len(currencies) > 1:
        return {"available": False, "reason": "Currencies differ; no combined calculation was made."}
    return None
