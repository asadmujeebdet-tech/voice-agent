"""Concurrent account fan-out helpers with currency and completeness safeguards."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json


def fanout(resources, fn, limit=4):
    results, failures = [], []
    with ThreadPoolExecutor(max_workers=max(1, min(limit, 8))) as pool:
        futures = {pool.submit(fn, r): r for r in resources}
        for future in as_completed(futures):
            resource = futures[future]
            try:
                results.append((resource, future.result()))
            except Exception:
                failures.append(resource)
    return results, failures


def subtotals(results):
    totals = {}
    for resource, value in results:
        currency = resource.currency
        totals[currency] = totals.get(currency, 0) + value
    return totals


from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from .analytics import run
from .core import periods


def portfolio_narrative(buckets, default_source="Portfolio"):
    """Build spoken text only from server-calculated, formatted values."""
    lines = []
    for bucket in buckets:
        source = bucket.get("source", default_source)
        currency = bucket.get("currency", "")
        top = bucket.get("top_account")
        metric = top.get("metric") if top else ""
        total = (
            next(
                (
                    cell.get("value", "—")
                    for cell in bucket.get("cards", [])
                    if cell.get("key") == metric
                ),
                "—",
            )
            if metric
            else "—"
        )
        line = f"{source}, {currency}: {metric} total {total}."
        if top:
            line += f" Top account by {metric}: {top['name']}, {top['value']}."
        line += " The account-by-account breakdown is available in the report."
        lines.append(line)
    return " ".join(lines)


def portfolio_cache_key(resource, plan, today=None):
    """Key a resource report by its resolved account-local dates, not relative labels."""
    window, prior = periods(plan, resource.zone, today)
    payload = {
        "resource": resource.key,
        "plan": plan.model_dump(),
        "start": window[0].isoformat(),
        "end": window[1].isoformat(),
        "compare_start": prior[0].isoformat() if prior else "",
        "compare_end": prior[1].isoformat() if prior else "",
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _run_portfolio_resource(registry, plan, resource, cache=None, cache_ttl=1800):
    if cache is not None:
        key = portfolio_cache_key(resource, plan)
        cached = cache.get_with_fetched(key, cache_ttl)
        if cached:
            result, cache_fetched = cached
            result = dict(result)
            result["fetched"] = result.get("fetched") or cache_fetched
            return result
    result = run(registry, plan, resource)
    if cache is not None:
        try:
            cache.put(key, result)
        except Exception:
            pass
    return result


def report_portfolio(registry, plan, resources, cache=None, cache_ttl=1800):
    from .analytics import fmt, change, ratio
    from .core import Problem, LABELS
    from .language import WORDS, KEYS
    from collections import defaultdict

    # Two logins may see the same publisher, customer or property.
    routes = defaultdict(list)
    for resource in resources:
        if resource.source != plan.tool:
            raise Problem("Group includes an incompatible data source.")
        routes[resource.id].append(resource)
    if plan.period in ("today", "this_month", "this_week"):
        cache_ttl = min(cache_ttl, 60)
    errors = {}

    def fetch(first):
        for r in routes[first.id]:
            try:
                return _run_portfolio_resource(registry, plan, r, cache, cache_ttl)
            except Problem as exc:
                errors[first.id] = str(exc)
            except Exception:
                errors[first.id] = "Incomplete Google response."
        raise Problem("No authorized route returned data.")

    pairs, failures = fanout([v[0] for v in routes.values()], fetch)
    warnings = []
    if len(routes) < len(resources):
        warnings.append(
            "Shared reporting IDs were counted once across Google identities."
        )
    if failures:
        warnings.append(
            "Some accounts failed; this is a partial portfolio, not a complete total. "
            + " ".join(
                f"{r.name} ({r.id}) · {errors.get(r.id, 'Unavailable')}"
                for r in failures
            )
        )
    if len({r.zone for r in resources}) > 1:
        warnings.append(
            "Accounts use different reporting time zones. Each range uses its own time zone."
        )
    grouped = defaultdict(list)
    for r, result in sorted(pairs, key=lambda item: item[0].key):
        warnings.extend(result.get("warnings", []))
        grouped[r.currency].append(
            dict(
                name=r.name,
                id=r.id,
                zone=r.zone,
                range=result.get("range", ""),
                fetched=result.get("fetched", ""),
                cards=result.get("cards", []),
                comparison=result.get("comparison", ""),
                answer=result.get("answer", ""),
                ranking=result.get("ranking", []),
            )
        )
    output = []
    lang = plan.language if plan.language in WORDS else "en"
    lines = []
    if failures:
        lines.append(
            {
                "ur": "کچھ اکاؤنٹس کا ڈیٹا دستیاب نہیں۔",
                "pa": "ਕੁਝ ਖਾਤਿਆਂ ਦਾ ਡਾਟਾ ਉਪਲਬਧ ਨਹੀਂ।",
            }.get(lang, "Partial coverage. Some accounts returned no usable data.")
        )
    title = dict(zip(KEYS, WORDS[lang].split("|"))).get(
        plan.metric, plan.metric.replace("_", " ")
    )
    for currency, accounts in sorted(grouped.items()):
        bucket = dict(
            currency=currency,
            accounts=accounts,
            cards=[],
            source="AdMob Mediation"
            if plan.group == "mediation"
            else LABELS[plan.tool],
        )

        def get(a, k, side):
            cell = next((x for x in a["cards"] if x["key"] == k), {})
            try:
                field = "exact" if side == "value" else "prior_exact"
                if field in cell:
                    return Decimal(cell[field]) if cell[field] is not None else None
                return Decimal(
                    cell.get(side, "—")
                    .replace(currency, "")
                    .replace(",", "")
                    .strip(" %s")
                )
            except InvalidOperation:
                return None

        def total(key, side):
            def summed(k):
                vals = [get(a, k, side) for a in accounts]
                return sum(vals) if None not in vals else None

            if key == "users" and len(accounts) > 1:
                return None
            rates = {
                "ctr": ("clicks", "impressions", 100),
                "impression_ctr": ("clicks", "impressions", 100),
                "cpc": ("spend", "clicks", 1),
                "conversion_rate": ("conversions", "interactions", 100),
                "match_rate": ("matched_requests", "ad_requests", 100),
            }
            if key in rates:
                num, den, factor = rates[key]
                n, d = summed(num), summed(den)
                return None if None in (n, d) else ratio(n, d, factor)
            if key in ("ecpm", "ad_load_latency"):
                if key == "ecpm" and plan.group != "mediation":
                    n, d = summed("revenue"), summed("impressions")
                    return None if None in (n, d) else ratio(n, d, 1000)
                weight = "impressions" if key == "ecpm" else "ad_requests"
                values = [(get(a, key, side), get(a, weight, side)) for a in accounts]
                if any(None in pair for pair in values):
                    return None
                return ratio(sum(x * y for x, y in values), summed(weight))
            return summed(key)

        for cell in accounts[0]["cards"]:
            k = cell["key"]
            value, prior = total(k, "value"), total(k, "prior")
            delta, pct = change(value, prior)
            bucket["cards"].append(
                dict(
                    key=k,
                    value=fmt(value, k, currency),
                    prior=fmt(prior, k, currency),
                    delta=fmt(delta, k, currency),
                    change=fmt(pct, "percent", ""),
                )
            )
        leaders = [(get(a, plan.metric, "value"), a) for a in accounts]
        leaders = [pair for pair in leaders if pair[0] is not None]
        if leaders:
            v, a = max(leaders, key=lambda x: x[0])
            bucket["top_account"] = dict(
                name=a["name"], value=fmt(v, plan.metric, currency), metric=plan.metric
            )
        if plan.metric == "users" and len(accounts) > 1:
            warnings.append(
                "Active users may overlap across properties. Only per-property counts are shown."
            )
        primary = next((c for c in bucket["cards"] if c["key"] == plan.metric), None)
        if primary and primary["value"] != "—":
            line = f"{bucket['source']} · {title} · {primary['value']}"
            if primary["change"] != "—":
                line += f" ({primary['change']})"
            lines.append(line)
        else:
            lines.append(
                f"{bucket['source']} · {title} · "
                + ", ".join(a["name"] + " " + a["answer"] for a in accounts)
            )
        output.append(bucket)
    fetched = max((r.get("fetched", "") for _, r in pairs), default="") or datetime.now(
        timezone.utc
    ).isoformat(timespec="seconds")
    return dict(
        identity="Combined accounts",
        source=LABELS[plan.tool],
        resource="Portfolio",
        id=f"{len(pairs)} of {len(routes)} accounts",
        zone="Per-account time zones",
        currency="Separate currencies",
        fetched=fetched,
        range="Per-account reporting windows",
        comparison="",
        plan=plan.model_dump(),
        cards=[],
        ranking=[],
        series=[],
        portfolio=output,
        warnings=list(dict.fromkeys(warnings)),
        answer=". ".join(lines)
        if output
        else "No account returned usable rows. Check the access details below.",
        spokenLanguage=lang if output else "en",
    )


def report_cross_source(registry, resources, base_plan, cache=None, cache_ttl=1800):
    """Fan out to each connected source without combining unlike financial measures."""
    from collections import defaultdict

    grouped = defaultdict(list)
    for resource in resources:
        grouped[resource.source].append(resource)
    metrics = {"ga4": "revenue", "admob": "revenue", "ads": "spend"}
    buckets = []
    warnings = []
    for source, items in grouped.items():
        plan = base_plan.model_copy(
            update={
                "tool": source,
                "metric": metrics[source],
                "group": "total",
                "action": "summary",
                "compare": "none",
                "match": "",
            }
        )
        result = (
            report_portfolio(registry, plan, items)
            if cache is None
            else report_portfolio(
                registry, plan, items, cache=cache, cache_ttl=cache_ttl
            )
        )
        warnings.extend(result.get("warnings", []))
        for bucket in result.get("portfolio", []):
            bucket["source"] = {
                "ga4": "GA4 revenue",
                "admob": "AdMob estimated earnings",
                "ads": "Google Ads spend",
            }[source]
            buckets.append(bucket)
    fetched_values = [
        account.get("fetched", "")
        for bucket in buckets
        for account in bucket.get("accounts", [])
        if account.get("fetched")
    ]
    fetched = (
        max(fetched_values)
        if fetched_values
        else datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    if any("Today is incomplete" in warning for warning in warnings):
        warnings.append(
            "Today is incomplete. Cross-source data fetched at " + fetched + " UTC."
        )
    return {
        "identity": "All connected Google accounts",
        "source": "Cross-source portfolio",
        "resource": "All connected accounts",
        "id": str(len({(r.source, r.id) for r in resources})) + " accounts",
        "zone": "Per-account time zones",
        "currency": "Separate source and currency subtotals",
        "fetched": fetched,
        "range": "Per-account reporting windows",
        "comparison": "",
        "plan": base_plan.model_dump(),
        "cards": [],
        "ranking": [],
        "series": [],
        "portfolio": buckets,
        "warnings": list(dict.fromkeys(warnings))
        + [
            "Source metrics are intentionally separate: GA4 total revenue, AdMob estimated earnings and Google Ads cost are not added together."
        ],
        "answer": (
            (
                "Partial coverage. "
                if any("partial portfolio" in w for w in warnings)
                else ""
            )
            + portfolio_narrative(buckets)
            if buckets
            else "No account returned usable rows. Check the access details below."
        )
        + (
            " Today is incomplete; data fetched at " + fetched + " UTC."
            if any("Today is incomplete" in warning for warning in warnings)
            else ""
        ),
        "spokenLanguage": base_plan.language,
    }
