"""Normalize Google report rows without guessing omitted metric values."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from .core import Problem
from .google import CAP, MOB


@dataclass
class Row:
    day: str
    id: str
    label: str
    values: dict


@dataclass
class Batch:
    currency: str
    rows: list[Row] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    totals: list[Row] | None = None


def number(raw):
    num = Decimal(str(raw))
    if not num.is_finite() or abs(num) > Decimal("1e30"):
        raise Problem("Invalid numeric value from Google.")
    return num


def day(value):
    return datetime.strptime(value, "%Y%m%d").date().isoformat()


def check_meta(r, cc, zone):
    if r.currency != cc or r.zone != zone:
        raise Problem(
            "Currency or time zone changed. Refresh accounts before reporting."
        )


class Reports:
    def __init__(self, google):
        self.g = google

    def admob(self, r, p, window):
        def parts(d):
            return {"year": d.year, "month": d.month, "day": d.day}

        mediation = p.group == "mediation"
        dims = (
            ["DATE"]
            + (["APP"] if p.group == "app" else [])
            + (
                [
                    "APP",
                    "COUNTRY",
                    "FORMAT",
                    "PLATFORM",
                    "APP_VERSION_NAME",
                    "MEDIATION_GROUP",
                    "AD_SOURCE",
                    "AD_SOURCE_INSTANCE",
                ]
                if mediation
                else []
            )
        )
        spec = {
            "dateRange": {"startDate": parts(window[0]), "endDate": parts(window[1])},
            "dimensions": dims,
            "metrics": ["ESTIMATED_EARNINGS", "IMPRESSIONS", "CLICKS"]
            + (
                [
                    "AD_REQUESTS",
                    "MATCHED_REQUESTS",
                    "MATCH_RATE",
                    "IMPRESSION_CTR",
                    "OBSERVED_ECPM",
                    "AD_LOAD_LATENCY",
                ]
                if mediation
                else []
            ),
            "localizationSettings": {"currencyCode": r.currency},
            "maxReportRows": CAP,
        }
        obj = self.g.request(
            r.owner,
            "admob",
            MOB
            + "/"
            + r.id
            + ("/mediationReport:generate" if mediation else "/networkReport:generate"),
            body={"reportSpec": spec},
        )
        if (
            not isinstance(obj, list)
            or len(obj) < 2
            or "header" not in obj[0]
            or "footer" not in obj[-1]
        ):
            raise Problem("Incomplete AdMob report. No totals returned.")
        header = obj[0]["header"]
        check_meta(
            r,
            header.get("localizationSettings", {}).get("currencyCode", r.currency),
            r.zone,
        )
        if header.get("dateRange", spec["dateRange"]) != spec["dateRange"]:
            raise Problem("AdMob returned a different date window.")
        if len(obj) - 2 >= CAP:
            raise Problem("AdMob row limit reached. Narrow dates.")
        out = Batch(
            r.currency,
            warnings=[
                "AdMob mediation report. Mediation metrics are distinct from AdMob Network totals."
                if mediation
                else "AdMob Network estimated earnings. Excludes third-party mediation revenue."
            ],
        )
        for w in obj[-1]["footer"].get("warnings", []):
            code = w["type"]
            if code not in ("DATA_DELAYED", "DATA_BEFORE_ACCOUNT_TIMEZONE_CHANGE"):
                raise Problem(
                    f"AdMob warning · {code}. Check the reporting window and account settings."
                )
            out.warnings.append("AdMob · " + code)
        for item in obj[1:-1]:
            row = item["row"]
            d = row["dimensionValues"]
            app = d["APP"] if p.group == "app" else {"value": "Total"}
            m = row["metricValues"]
            key = app["value"]
            label = app.get("displayLabel") or key
            if mediation:
                mg = d.get("MEDIATION_GROUP", {})
                ad = d.get("AD_SOURCE", {})
                instance = d.get("AD_SOURCE_INSTANCE", {})
                platform = d.get("PLATFORM", {})
                app_version = d.get("APP_VERSION_NAME", {})
                app_dim = d.get("APP", {})
                country = d.get("COUNTRY", {})
                fmt = d.get("FORMAT", {})
                key = "|".join(
                    str(x.get("value", ""))
                    for x in (
                        app_dim,
                        country,
                        fmt,
                        platform,
                        app_version,
                        mg,
                        ad,
                        instance,
                    )
                )
                label = " · ".join(
                    str(x.get("displayLabel", x.get("value", "")))
                    for x in (
                        app_dim,
                        country,
                        fmt,
                        platform,
                        app_version,
                        mg,
                        ad,
                        instance,
                    )
                    if x.get("value")
                )
            values = {
                "revenue": number(m["ESTIMATED_EARNINGS"]["microsValue"]) / 1000000,
                "clicks": number(m["CLICKS"]["integerValue"]),
                "impressions": number(m["IMPRESSIONS"]["integerValue"]),
            }
            if mediation:
                values.update(
                    {
                        "ad_requests": number(m["AD_REQUESTS"]["integerValue"]),
                        "matched_requests": number(
                            m["MATCHED_REQUESTS"]["integerValue"]
                        ),
                        "match_rate": number(m["MATCH_RATE"]["doubleValue"]) * 100,
                        "impression_ctr": number(m["IMPRESSION_CTR"]["doubleValue"])
                        * 100,
                        "ecpm": number(m["OBSERVED_ECPM"]["microsValue"]) / 1000000,
                        "ad_load_latency": number(m["AD_LOAD_LATENCY"]["doubleValue"]),
                    }
                )
            out.rows.append(
                Row(
                    day(d["DATE"]["value"]),
                    key,
                    label,
                    values,
                )
            )
        return out

    def ads(self, r, p, window):
        if p.metric == "campaigns":
            query = (
                "SELECT customer.currency_code, customer.time_zone, campaign.id, "
                "campaign.name, campaign.status FROM campaign "
                "WHERE campaign.status != 'REMOVED'"
            )
            rows = self.g.search(r.owner, r.id, query, r.manager)
            ids = set()
            for row in rows:
                check_meta(r, row["customer"]["currencyCode"], row["customer"]["timeZone"])
                ids.add(str(row["campaign"]["id"]))
            return Batch(
                r.currency,
                [Row("", "total", "All non-removed campaigns", {"campaigns": number(len(ids))})],
            )
        query = (
            "SELECT customer.currency_code, customer.time_zone, segments.date, campaign.id, campaign.name, "
            "campaign.app_campaign_setting.app_id, metrics.cost_micros, metrics.impressions, metrics.clicks, "
            "metrics.interactions, metrics.conversions FROM campaign "
            f"WHERE segments.date BETWEEN '{window[0]}' AND '{window[1]}'"
        )
        rows = self.g.search(r.owner, r.id, query, r.manager)
        out = Batch(r.currency)
        if p.group == "app":
            out.warnings.append(
                "Only Ads campaigns with an explicit app ID. No name matching to publishers or GA4."
            )
        for row in rows:
            check_meta(r, row["customer"]["currencyCode"], row["customer"]["timeZone"])
            c = row["campaign"]
            m = row["metrics"]
            key = label = "Total"
            if p.group == "campaign":
                key, label = c["id"], c["name"]
            if p.group == "app":
                key = label = c.get("appCampaignSetting", {}).get("appId")
                if not key:
                    continue
            out.rows.append(
                Row(
                    row["segments"]["date"],
                    key,
                    label,
                    {
                        "spend": number(m["costMicros"]) / 1000000,
                        "clicks": number(m["clicks"]),
                        "conversions": number(m["conversions"]),
                        "impressions": number(m["impressions"]),
                        "interactions": number(m["interactions"]),
                    },
                )
            )
        return out

    def ga4(self, r, p, window):
        live = p.tool == "realtime"
        method = "runRealtimeReport" if live else "runReport"
        url = f"https://analyticsdata.googleapis.com/v1beta/properties/{r.id}:{method}"
        metric = {
            "users": "activeUsers",
            "new_users": "newUsers",
            "total_users": "totalUsers",
            "events": "eventCount",
            "sessions": "sessions",
            "engaged_sessions": "engagedSessions",
            "engagement_rate": "engagementRate",
            "revenue": "totalRevenue",
            "key_events": "keyEvents",
        }[p.metric]
        breakdown = {
            "total": [],
            "app": ["streamId", "streamName", "platform"],
            "campaign": ["sessionCampaignId", "sessionCampaignName"],
            "event": ["eventName"],
            "screen": ["unifiedScreenClass"],
            "version": ["appVersion"],
        }[p.group]
        output = Batch(r.currency)
        if p.group == "app":
            output.warnings.append("GA4 app streams only. Web streams are excluded.")
        if p.group == "campaign":
            output.warnings.append(
                "GA4 session campaign attribution. This is separate from Google Ads."
            )

        def fetch(daily):
            dims = (["date"] if daily else []) + breakdown
            body = {
                "dimensions": [{"name": d} for d in dims],
                "metrics": [{"name": metric}],
                "limit": str(CAP),
            }
            if live:
                body["minuteRanges"] = [{"startMinutesAgo": 29, "endMinutesAgo": 0}]
            else:
                body["dateRanges"] = [
                    {"startDate": str(window[0]), "endDate": str(window[1])}
                ]
                if p.metric == "revenue":
                    body["currencyCode"] = r.currency
                if getattr(p, "dimension_filter", ""):
                    field, _, value = p.dimension_filter.partition("=")
                    body["dimensionFilter"] = {
                        "filter": {
                            "fieldName": field,
                            "stringFilter": {
                                "matchType": "EXACT",
                                "value": value,
                            },
                        }
                    }
                if p.action == "funnel" and p.steps:
                    field = (
                        "eventName" if p.group == "event" else "unifiedScreenClass"
                    )
                    body["dimensionFilter"] = {
                        "filter": {
                            "fieldName": field,
                            "inListFilter": {"values": list(p.steps)},
                        }
                    }
            data = self.g.request(r.owner, "ga4", url, body=body)
            meta = data.get("metadata", {})
            if meta.get("schemaRestrictionResponse", {}).get(
                "activeMetricRestrictions"
            ):
                raise Problem("GA4 restricted this metric. Check property permissions.")
            check_meta(
                r, meta.get("currencyCode", r.currency), meta.get("timeZone", r.zone)
            )
            if (
                meta.get("subjectToThresholding")
                or meta.get("dataLossFromOtherRow")
                or meta.get("samplingMetadatas")
            ):
                output.warnings.append(
                    "GA4 applied thresholds, grouping or sampling. Some detail may be missing."
                )
            rows = data.get("rows", [])
            if len(rows) != int(data.get("rowCount", len(rows))) or len(rows) >= CAP:
                raise Problem("GA4 returned an incomplete report. Narrow the dates.")
            results = []
            for row in rows:
                values = [x["value"] for x in row.get("dimensionValues", [])]
                if len(values) != len(dims):
                    raise Problem("Unexpected GA4 dimensions.")
                stamp = day(values.pop(0)) if daily else ""
                key = label = "Total"
                if values:
                    if len(values) == 1:
                        key = label = values[0]
                    else:
                        key, label = values[:2]
                    if p.group == "app" and values[2].lower() not in ("android", "ios"):
                        continue
                    if p.group == "campaign" and key in ("", "(not set)", "(direct)"):
                        key = label
                results.append(
                    Row(
                        stamp,
                        key,
                        label,
                        {p.metric: number(row["metricValues"][0]["value"])},
                    )
                )
            return results

        output.rows = fetch(not live)
        if not live and output.rows and p.metric in (
            "users",
            "new_users",
            "total_users",
            "sessions",
            "engaged_sessions",
            "engagement_rate",
        ):
            output.totals = fetch(False)
        return output

    realtime = ga4
