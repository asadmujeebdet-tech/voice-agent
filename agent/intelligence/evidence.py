"""Convert reporting-reader output into traceable, typed evidence."""
from pydantic import Field

from ..core import Strict, Problem


class Evidence(Strict):
    source: str
    metric: str
    resource: str
    resource_id: str
    timezone: str
    currency: str
    date_range: str
    comparison_range: str = ""
    fetched_at: str
    value: str = ""
    prior_value: str = ""
    ranking: list[dict] = Field(default_factory=list)
    status: str = "complete"
    warnings: list[str] = Field(default_factory=list)


def _metric_card(result, metric):
    for card in result.get("cards", []):
        if card.get("key") == metric:
            return card
    return None


def build_evidence(plan, resources, result):
    """Evidence values are copied only from backend reader output, never model text."""
    if not isinstance(result, dict) or not result.get("answer"):
        raise Problem("The reporting tool returned no verifiable evidence.")
    source = "ga4" if plan.tool == "realtime" else plan.tool
    warnings = list(result.get("warnings", []))
    card = _metric_card(result, plan.metric)
    value = str(card.get("exact") or card.get("value") or "") if card else ""
    prior = str(card.get("prior_exact") or card.get("prior") or "") if card else ""
    if value.strip() in ("", "—", "-"):
        value = ""
    if prior.strip() in ("", "—", "-"):
        prior = ""
    if not value and result.get("portfolio"):
        parts = []
        prior_parts = []
        for bucket in result["portfolio"]:
            item = _metric_card(bucket, plan.metric)
            if item:
                bucket_value = str(item.get("value", "—"))
                bucket_prior = str(item.get("prior", "—"))
                if bucket_value.strip() not in ("", "—", "-"):
                    parts.append(f'{bucket.get("currency", "")}: {bucket_value}')
                if bucket_prior.strip() not in ("", "—", "-"):
                    prior_parts.append(f'{bucket.get("currency", "")}: {bucket_prior}')
        value = "; ".join(parts)
        if not prior:
            prior = "; ".join(prior_parts)
    if not value and not result.get("ranking"):
        raise Problem("The requested metric is absent from the reporting response.")
    partial = any("partial" in str(w).casefold() or "some accounts failed" in str(w).casefold() for w in warnings)
    return Evidence(
        source=source,
        metric=plan.metric,
        resource=str(result.get("resource") or ", ".join(r.name for r in resources)),
        resource_id=str(result.get("id") or ", ".join(r.id for r in resources)),
        timezone=str(result.get("zone") or (resources[0].zone if resources else "")),
        currency=str(result.get("currency") or (resources[0].currency if len({r.currency for r in resources}) == 1 and resources else "Multiple")),
        date_range=str(result.get("range") or ""),
        comparison_range=str(result.get("comparison") or ""),
        fetched_at=str(result.get("fetched") or ""),
        value=value,
        prior_value=prior,
        ranking=list(result.get("ranking", [])),
        status="partial" if partial else "complete",
        warnings=warnings,
    )
