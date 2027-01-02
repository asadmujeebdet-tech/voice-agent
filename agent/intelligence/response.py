"""Compose multi-source replies exclusively from verified report-reader output."""
from .calculations import cross_source_financial_difference, same_metric_change


def compose_response(request, results, evidence):
    lines = []
    warnings = []
    portfolio = []
    for task, result in zip(request.tasks, results):
        plan = task.plan
        label = {"ga4": "GA4", "realtime": "GA4 Realtime", "ads": "Google Ads", "admob": "AdMob"}.get(plan.tool, plan.tool)
        answer = str(result.get("answer") or "").strip()
        if answer:
            lines.append(f"{label} · {plan.metric.replace('_', ' ')}: {answer}")
        warnings.extend(result.get("warnings", []))
        portfolio.extend(result.get("portfolio", []))
    distinction = cross_source_financial_difference(evidence)
    if distinction and not distinction.get("available", True):
        warnings.append(distinction["reason"])
    calculations = []
    if "compare" in request.analysis or any(x.plan.compare != "none" for x in request.tasks):
        for item in evidence:
            change = same_metric_change([item])
            if change:
                calculations.append(change)
                lines.append(
                    f'{item.source.upper()} {item.metric.replace("_", " ")} changed by '
                    f'{change["delta"]} {item.currency} ({change["percent_change"]}%) versus its comparison period.'
                )
    if not lines:
        lines.append("No verified reporting values were returned. No figures have been assumed.")
    return {
        "identity": "Multi-source analysis",
        "source": "Cross-source analytics",
        "resource": "Authorized reporting resources",
        "id": str(len(results)) + " reporting tasks",
        "zone": "Per-resource reporting time zones",
        "currency": "Source currencies kept separate",
        "fetched": max((x.fetched_at for x in evidence if x.fetched_at), default=""),
        "range": "Per-task reporting windows",
        "comparison": "",
        "plan": {
            "intent": request.intent,
            "tasks": [x.plan.model_dump() for x in request.tasks],
            "analysis": request.analysis,
        },
        "cards": [],
        "ranking": [],
        "series": [],
        "portfolio": portfolio,
        "evidence": [x.model_dump() for x in evidence],
        "calculations": calculations,
        "warnings": list(dict.fromkeys(warnings)),
        "answer": " ".join(lines),
        "spokenLanguage": request.language,
    }
