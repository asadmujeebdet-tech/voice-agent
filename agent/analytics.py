"""All arithmetic and narrative evidence originates in the backend."""

from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, localcontext
from statistics import median
from zoneinfo import ZoneInfo

from .core import DAY, LABELS, Problem, periods
from .language import explain


def ratio(a, b, factor=1):
    return None if b == 0 else a * factor / b


def aggregate(rows):
    if not rows:
        return {}
    fields = rows[0].values.keys()
    if any(row.values.keys() != fields for row in rows):
        raise Problem("Incomplete report fields.")
    result = {k: sum(row.values[k] for row in rows) for k in fields}
    if "impressions" in fields:
        result["ctr"] = ratio(result["clicks"], result["impressions"], 100)
    if "ecpm" in fields and "impressions" in fields:
        result["ecpm"] = ratio(
            sum(row.values["ecpm"] * row.values["impressions"] for row in rows),
            result["impressions"],
        )
    elif "revenue" in fields and "impressions" in fields:
        result["ecpm"] = ratio(result["revenue"], result["impressions"], 1000)
    if "matched_requests" in fields:
        result["match_rate"] = ratio(
            result["matched_requests"], result.get("ad_requests", 0), 100
        )
    if "clicks" in fields and "impressions" in fields:
        result["impression_ctr"] = ratio(result["clicks"], result["impressions"], 100)
    if "ad_load_latency" in fields and "ad_requests" in fields:
        result["ad_load_latency"] = ratio(
            sum(
                row.values["ad_load_latency"] * row.values["ad_requests"]
                for row in rows
            ),
            result["ad_requests"],
        )
    if "spend" in fields:
        result["cpc"] = ratio(result["spend"], result["clicks"])
        result["conversion_rate"] = ratio(
            result["conversions"], result["interactions"], 100
        )
    return result


def change(value, prior):
    if value is None or prior is None:
        return None, None
    delta = value - prior
    return delta, ratio(delta, abs(prior), 100)


def fmt(value, metric, cc):
    if value is None:
        return "—"
    precision = 6 if metric in ("spend", "revenue", "cpc", "ecpm") else 4
    val = f"{value:,.{precision}f}".rstrip("0").rstrip(".")
    if val in ("0", "-0") and value:
        val = f"{value:.3E}"
    if metric in ("spend", "revenue", "cpc", "ecpm"):
        return f"{val} {cc}"
    if metric == "engagement_rate":
        # GA4 returns a 0-1 ratio.
        return f"{value * 100:,.2f}".rstrip("0").rstrip(".") + "%"
    if metric in ("ctr", "conversion_rate", "impression_ctr", "match_rate", "percent"):
        return val + "%"
    if metric == "ad_load_latency":
        return val + " s"
    return val


def outlier(points, value):
    if len(points) != 7 or value is None or None in points:
        return None
    mid = median(points)
    mad = median([abs(x - mid) for x in points])
    if not mad:
        return (value != mid) if len(set(points)) == 1 else None
    return abs(value - mid) * Decimal("0.67449") > Decimal("3.5") * mad


def funnel_steps(steps, values_by_name):
    """Ordered drop-off from same-period unique-user counts per step.

    This is an aggregate funnel (unique users per event/screen in the
    period), not a sequential GA4 funnel exploration: a user counted
    at a later step is not guaranteed to be a subset of an earlier
    step, and returning users may skip intermediate steps. Callers
    must surface that caveat. Missing steps count as 0 and are flagged.
    """
    out = []
    first = None
    previous = None
    for name in steps:
        value = values_by_name.get(name)
        missing = value is None
        value = 0 if missing else value
        if first is None:
            first = value
        out.append(
            {
                "name": name,
                "users": value,
                "missing": missing,
                "conversion_from_first_pct": (
                    round(value * 100 / first, 1) if first else None
                ),
                "conversion_from_previous_pct": (
                    round(value * 100 / previous, 1)
                    if previous
                    else (100.0 if previous is None and value else None)
                ),
                "drop_from_previous": (
                    None if previous is None else previous - value
                ),
                "drop_from_previous_pct": (
                    round((previous - value) * 100 / previous, 1)
                    if previous
                    else None
                ),
            }
        )
        previous = value
    return out


def by_id(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row.id].append(row)
    return groups


def analyze(batch, r, p, window, matched=None):
    if batch.currency != r.currency:
        raise Problem("Mixed currencies blocked.")
    rows = batch.rows
    if window:
        if any(
            not window[0] <= date.fromisoformat(row.day) <= window[1] for row in rows
        ):
            raise Problem("Unexpected dates in Google response.")
    if p.match:
        if matched is None:
            needle = p.match.casefold()
            exact = {
                x.id for x in rows if needle in (x.id.casefold(), x.label.casefold())
            }
            keys = exact or {x.id for x in rows if needle in x.label.casefold()}
            if len(keys) != 1:
                raise Problem(
                    "Filter matched no rows or multiple entities. Use a unique name or ID."
                )
            matched = keys.pop()
        rows = [x for x in rows if x.id == matched]
    if not rows:
        return {}, [], [], matched
    totals = (
        rows
        if batch.totals is None
        else [x for x in batch.totals if matched is None or x.id == matched]
    )
    if not totals:
        raise Problem("Period total missing from GA4.")
    rank = []
    groups = by_id(totals)
    if p.group != "total":
        for key, members in groups.items():
            values = aggregate(members)
            rank.append((key, members[0].label, values))
        rank.sort(
            key=lambda x: (
                x[2][p.metric] is None,
                (x[2][p.metric] or 0) * (1 if p.order == "low" else -1),
                x[0],
            )
        )
    if batch.totals is not None and len(groups) > 1:
        batch.warnings.append(
            "Distinct counts across groups may overlap. Select one entity for totals and daily analysis."
        )
        return {}, rank, [], matched
    values = aggregate(totals)
    series = []
    if window:
        days = defaultdict(list)
        for row in rows:
            days[row.day].append(row)
        if len(days) < (window[1] - window[0]).days + 1:
            batch.warnings.append(
                "Missing dates are gaps. APIs may omit rows with no activity."
            )
        history = []
        d = window[0]
        while d <= window[1]:
            v = aggregate(days[d.isoformat()]).get(p.metric)
            delta, pct = change(v, history[-1] if history else None)
            series.append(
                {
                    "date": str(d),
                    "y": float(v) if v is not None else None,
                    "value": fmt(v, p.metric, r.currency),
                    "delta": fmt(delta, p.metric, r.currency).replace("%", " pp"),
                    "change": fmt(pct, "percent", ""),
                    "flag": outlier(history[-7:], v),
                }
            )
            history.append(v)
            d += DAY
    return values, rank, series, matched


def run(registry, p, r):
    with localcontext() as ctx:
        ctx.prec = 48
        window, prior = (
            (None, None)
            if p.tool == "realtime" or p.metric == "campaigns"
            else periods(p, r.zone)
        )
        batch = registry.read(p, r, window)
        values, rank, series, match = analyze(batch, r, p, window)
        if not values and not rank:
            raise Problem("No report rows for this selection. No zero assumed.")
        warnings = batch.warnings
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if window and window[1] >= datetime.now(ZoneInfo(r.zone)).date():
            warnings.append(
                "Today is incomplete in this reporting time zone. Data fetched at "
                + timestamp
                + " UTC."
            )
        if p.tool == "ads" and p.metric != "campaigns":
            warnings.append(
                "Conversion rate uses conversions / interactions. Recent conversions may change."
            )
        old = {}
        old_rank = {}
        if prior:
            previous = registry.read(p, r, prior)
            old, old_list, _, _ = analyze(previous, r, p, prior, match)
            old_rank = {k: vals for k, _, vals in old_list}
            warnings.extend(previous.warnings)
            if not old and not old_rank:
                warnings.append("Comparison returned no rows.")
            if window[0] <= prior[1] and prior[0] <= window[1]:
                warnings.append("Comparison windows overlap.")

        if values and p.metric not in values:
            raise Problem(
                "The selected metric was not returned. Check its reporting source or select Mediation."
            )

        def cell(k, v, base):
            delta, pct = change(v, base)
            return {
                "key": k,
                "exact": str(v) if v is not None else None,
                "prior_exact": str(base) if base is not None else None,
                "value": fmt(v, k, r.currency),
                "prior": fmt(base, k, r.currency),
                "delta": fmt(delta, k, r.currency).replace("%", " pp"),
                "change": fmt(pct, "percent", ""),
            }

        cards = [
            cell(k, values[k], old.get(k))
            for k in sorted(values, key=lambda k: k != p.metric)
        ]
        leaders = [
            {
                "id": key,
                "name": name,
                **cell(p.metric, v[p.metric], old_rank.get(key, {}).get(p.metric)),
            }
            for key, name, v in rank[: p.limit]
        ]
        if p.action == "anomaly" and not any(x["flag"] is not None for x in series):
            warnings.append(
                "No testable baseline. Use at least eight consecutive observed days."
            )
        if p.action == "rank" and not any(x["value"] != "—" for x in leaders):
            warnings.append("No defined ranking values for this period.")
        result = {
            "source": "AdMob Mediation" if p.group == "mediation" else LABELS[p.tool],
            "resource": r.name,
            "id": r.id,
            "zone": r.zone,
            "currency": r.currency,
            "fetched": timestamp,
            "range": (
                "All non-removed campaigns"
                if p.metric == "campaigns"
                else " – ".join(map(str, window))
                if window
                else "Last 30 minutes · " + timestamp
            ),
            "comparison": " – ".join(map(str, prior)) if prior else "",
            "plan": p.model_dump(),
            "cards": cards,
            "ranking": leaders,
            "series": series,
            "warnings": list(dict.fromkeys(warnings)),
        }
        if p.action == "funnel":
            by_name = {name: v[p.metric] for _key, name, v in rank}
            steps = funnel_steps(p.steps, by_name)
            result["funnel"] = steps
            result["ranking"] = [
                {
                    "id": s["name"],
                    "name": s["name"],
                    **cell(p.metric, s["users"], None),
                }
                for s in steps
            ]
            warnings.append(
                "Aggregate funnel: unique users per step in the period, "
                "not a sequential funnel. Returning users may skip steps."
            )
            result["warnings"] = list(dict.fromkeys(warnings))
            if steps and steps[0]["users"]:
                last = steps[-1]
                biggest = max(
                    steps[1:],
                    key=lambda s: s["drop_from_previous_pct"] or 0,
                    default=None,
                )
                answer = (
                    f"{steps[0]['name']}: {fmt(steps[0]['users'], p.metric, r.currency)} users. "
                    f"{last['name']}: {fmt(last['users'], p.metric, r.currency)} users "
                    f"({last['conversion_from_first_pct']}% of the first step, "
                    f"{round(100 - (last['conversion_from_first_pct'] or 0), 1)}% drop-off)."
                )
                if biggest and biggest["drop_from_previous"]:
                    answer += (
                        f" Biggest drop is before {biggest['name']}: "
                        f"{fmt(biggest['drop_from_previous'], p.metric, r.currency)} users "
                        f"({biggest['drop_from_previous_pct']}%)."
                    )
                result["answer"] = answer
                result["spokenLanguage"] = p.language
                return result
        result["answer"], result["spokenLanguage"] = explain(result)
        return result
