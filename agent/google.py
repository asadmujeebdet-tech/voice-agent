"""Read-only REST transport. Paths and GAQL templates originate here only."""

import re
from concurrent.futures import ThreadPoolExecutor
import time
import threading
from zoneinfo import ZoneInfo

import httpx

from .core import Problem, Resource

MOB = "https://admob.googleapis.com/v1/accounts"
CAP = 100000


class Google:
    def __init__(self, auth, cfg, client=None):
        self.auth = auth
        self.cfg = cfg
        self.http = client or httpx.Client(timeout=45, trust_env=False)
        self.ads = "https://googleads.googleapis.com/" + cfg.ads_version + "/"
        self.stats_lock = threading.Lock()
        self.stats = {"requests": 0, "retries": 0, "errors": 0, "by_source": {}}

    def request(self, owner, source, url, *, body=None, params=None, manager=""):
        headers = {}
        if source == "ads":
            developer_token = str(getattr(self.cfg, "ads_developer_token", "")).strip()
            if not developer_token:
                raise Problem(
                    "Google Ads is connected but cannot be queried yet: add your Google Ads API developer token to %LOCALAPPDATA%\\VoiceAgent\\config.json as ads_developer_token, then restart Voice Agent."
                )
            headers["developer-token"] = developer_token
            if manager:
                headers["login-customer-id"] = manager
        status = None
        with self.stats_lock:
            self.stats["requests"] += 1
            self.stats["by_source"][source] = self.stats["by_source"].get(source, 0) + 1
        for attempt in range(3):
            headers["Authorization"] = "Bearer " + self.auth.access(
                owner, source, attempt > 0 and status == 401
            )
            try:
                res = self.http.request(
                    "GET" if body is None else "POST",
                    url,
                    headers=headers,
                    params=params,
                    json=body,
                )
            except httpx.HTTPError:
                raise Problem(
                    f"{source} connection failed. Check internet and retry."
                ) from None
            status = res.status_code
            if status == 200:
                return res.json()
            if status == 401 and not attempt:
                with self.stats_lock:
                    self.stats["retries"] += 1
                continue
            if status in (429, 500, 502, 503, 504) and attempt < 2:
                with self.stats_lock:
                    self.stats["retries"] += 1
                time.sleep(1 + attempt)
                continue
            reason = ""
            try:
                details = res.json()["error"].get("details", [])
                for detail in details:
                    codes = [detail.get("reason", "")] + [
                        v
                        for e in detail.get("errors", [])
                        for v in e.get("errorCode", {}).values()
                    ]
                    reason += "".join(
                        " · " + c for c in codes if re.fullmatch("[A-Z_]{3,70}", c)
                    )
            except (ValueError, AttributeError, KeyError, TypeError):
                pass
            if "CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION" in reason:
                raise Problem(
                    "Google Ads requires production access for this Cloud project. Request access in Google Cloud → Google Ads API → Overview."
                )
            message = {
                400: "Check field compatibility, API version, date range and account status.",
                401: "Reconnect Google identity.",
                403: "Check granted scopes, API activation, Google Ads API project access level and account permissions.",
                404: "Resource or version unavailable. Refresh account discovery.",
                429: "Quota reached. Try later.",
            }.get(status, "Service unavailable. Retry later.")
            with self.stats_lock:
                self.stats["errors"] += 1
            raise Problem(f"{source} HTTP {status}{reason[:160]} · {message}")

    def usage(self):
        with self.stats_lock:
            return {
                "requests": self.stats["requests"],
                "retries": self.stats["retries"],
                "errors": self.stats["errors"],
                "by_source": dict(self.stats["by_source"]),
            }

    def pages(self, owner, source, url, key):
        params = {}
        for _ in range(100):
            page = self.request(owner, source, url, params=params)
            yield from page.get(key, [])
            if not page.get("nextPageToken"):
                return
            params = {"pageToken": page["nextPageToken"]}
        raise Problem("Discovery exceeded its safety limit.")

    def search(self, owner, cid, query, manager=""):
        if not re.fullmatch("[0-9]{1,20}", cid) or not query.startswith("SELECT "):
            raise Problem("Invalid Ads query.")
        body = {"query": query}
        url = self.ads + "customers/" + cid + "/googleAds:search"
        rows = []
        for _ in range(50):
            reply = self.request(owner, "ads", url, body=body, manager=manager)
            rows.extend(reply.get("results", []))
            if len(rows) > CAP:
                break
            if not reply.get("nextPageToken"):
                return rows
            body["pageToken"] = reply["nextPageToken"]
        raise Problem("Ads report too large. Narrow the dates.")

    def ga4_metadata(self, owner, property_id):
        if not re.fullmatch(r"[0-9]{1,20}", property_id):
            raise Problem("Invalid GA4 property identifier.")
        url = f"https://analyticsdata.googleapis.com/v1beta/properties/{property_id}/metadata"
        return self.request(owner, "ga4", url)

    def ads_fields(self, owner, customer_id, manager=""):
        if not re.fullmatch(r"[0-9]{1,20}", customer_id):
            raise Problem("Invalid Ads customer identifier.")
        url = self.ads + "googleAdsFields:search"
        body = {"query": "SELECT name, category, data_type, is_selectable, is_filterable, is_sortable, selectable_with FROM google_ads_fields"}
        reply = self.request(owner, "ads", url, body=body, manager=manager)
        return reply.get("results", []) if isinstance(reply, dict) else []

    def discover(self, owner):
        found = {}
        issues = []

        def record(source, rid, label, zone, cc, manager=""):
            ZoneInfo(zone)
            r = Resource(
                owner=owner,
                source=source,
                id=rid,
                name=label or rid,
                zone=zone,
                currency=cc,
                manager=manager,
            )
            if r.key not in found or not manager:
                found[r.key] = r

        def attempt(title, fn):
            try:
                fn()
            except Problem as e:
                issues.append(f"{title} · {e}")
            except Exception:
                issues.append(
                    f"{title} · Could not verify account metadata. Check access and retry."
                )

        def publisher(data):
            record(
                "admob",
                data["publisherId"],
                data["publisherId"],
                data["reportingTimeZone"],
                data["currencyCode"],
            )

        def network():
            for data in self.pages(owner, "admob", MOB, "account"):
                publisher(data)

        def customers():
            def children(cid):
                direct = self.search(
                    owner,
                    cid,
                    "SELECT customer.id, customer.descriptive_name, customer.manager, customer.currency_code, customer.time_zone, customer.status FROM customer",
                )
                me = direct[0]["customer"]
                if not me.get("manager"):
                    if me["status"] == "ENABLED":
                        record(
                            "ads",
                            cid,
                            me.get("descriptiveName"),
                            me["timeZone"],
                            me["currencyCode"],
                        )
                    return
                q = "SELECT customer_client.id, customer_client.manager, customer_client.descriptive_name, customer_client.currency_code, customer_client.time_zone, customer_client.level, customer_client.status FROM customer_client"
                for row in self.search(owner, cid, q, cid):
                    c = row["customerClient"]
                    if c.get("manager") or c.get("status") != "ENABLED":
                        continue
                    record(
                        "ads",
                        c["id"],
                        c.get("descriptiveName"),
                        c["timeZone"],
                        c["currencyCode"],
                        cid if c["id"] != cid else "",
                    )

            for name in self.request(
                owner, "ads", self.ads + "customers:listAccessibleCustomers"
            ).get("resourceNames", []):
                attempt(name, lambda: children(name.split("/")[-1]))

        def analytics():
            base = "https://analyticsadmin.googleapis.com/v1beta/"

            def property_info(path):
                if not re.fullmatch(r"properties/[0-9]{1,20}", path):
                    raise Problem("Invalid GA4 property identifier.")
                item = self.request(owner, "ga4", base + path)
                record(
                    "ga4",
                    path.split("/")[-1],
                    item.get("displayName"),
                    item["timeZone"],
                    item["currencyCode"],
                )

            paths = list(
                dict.fromkeys(
                    prop.get("property", "")
                    for summary in self.pages(
                        owner, "ga4", base + "accountSummaries", "accountSummaries"
                    )
                    for prop in summary.get("propertySummaries", [])
                )
            )

            def lookup(path):
                attempt("GA4 " + path, lambda: property_info(path))

            with ThreadPoolExecutor(max_workers=3) as pool:
                list(pool.map(lookup, paths))

        attempt("AdMob", network)
        for pub in self.cfg.publishers:
            if not any(x.id == pub for x in found.values()):
                attempt(
                    pub,
                    lambda: publisher(self.request(owner, "admob", MOB + "/" + pub)),
                )
        attempt("Google Ads", customers)
        attempt("GA4", analytics)
        order = {"ga4": 0, "admob": 1, "ads": 2}
        for source in order:
            if not any(x.source == source for x in found.values()):
                issues.append(f"{source} · No reporting account discovered.")
        return sorted(found.values(), key=lambda r: order[r.source]), issues
