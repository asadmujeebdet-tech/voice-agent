"""Data contracts shared by the model, UI and report engine."""

import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.getenv("LOCALAPPDATA", Path.home())) / "VoiceAgent"
ORIGIN = "http://127.0.0.1:8765"


class Problem(Exception):
    """Only safe, user-facing messages belong here."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Settings(Strict):
    model: str = Field(default="qwen3:4b", pattern=r"^[a-zA-Z0-9._:-]{1,80}$")
    threads: int = Field(default=4, ge=1, le=12)
    whisper: Literal["tiny", "base", "small", "medium", "large-v3-turbo"] = "small"
    ads_version: str = Field(default="v26", pattern=r"^v[1-9][0-9]$")
    ads_developer_token: str = Field(default="", max_length=128)
    voices: dict[str, str] = {}
    publishers: list[str] = Field(default=[], max_length=30)
    prefetch_interval_minutes: int = Field(default=0, ge=0, le=1440)
    prefetch_ttl_seconds: int = Field(default=1800, ge=300, le=86400)
    # Spoken/colloquial name -> exact GA4 property / AdMob app / Ads
    # account name, e.g. {"voice changer": "voice-translator-5067c"}.
    # Resolved deterministically before planning; the model never
    # invents an entity mapping.
    entity_aliases: dict[str, str] = Field(default_factory=dict, max_length=100)
    # LLM provider: local Ollama now; "openai_compatible" for a paid
    # API after approval. The API key itself is never stored here —
    # it is read from the VOICE_AGENT_API_KEY environment variable.
    provider: Literal["ollama", "openai_compatible"] = "ollama"
    api_base_url: str = Field(default="", max_length=200)
    api_model: str = Field(default="", max_length=100)

    @model_validator(mode="after")
    def safety(self):
        if any(not re.fullmatch(r"pub-\d{16}", p) for p in self.publishers):
            raise ValueError("Invalid publisher ID")
        if "cloud" in self.model.lower():
            raise ValueError("Choose an offline model")
        return self


def settings():
    path = HOME / "config.json"
    return Settings.model_validate_json(
        path.read_bytes()
        if path.exists()
        else (ROOT / "config.example.json").read_bytes()
    )


Source = Literal["ga4", "realtime", "admob", "ads", "clarify"]
METRICS = {
    "ga4": (
        "users",
        "new_users",
        "total_users",
        "events",
        "sessions",
        "engaged_sessions",
        "engagement_rate",
        "key_events",
        "revenue",
    ),
    "realtime": ("users", "events"),
    "ads": (
        "spend",
        "campaigns",
        "clicks",
        "impressions",
        "ctr",
        "cpc",
        "conversions",
        "conversion_rate",
        "interactions",
    ),
    "admob": (
        "revenue",
        "clicks",
        "impressions",
        "ctr",
        "ad_requests",
        "matched_requests",
        "match_rate",
        "impression_ctr",
        "ecpm",
        "ad_load_latency",
    ),
}
GROUPS = {
    "ga4": {"total", "app", "campaign", "event", "screen", "version"},
    "realtime": {"total"},
    "ads": {"total", "campaign", "app"},
    "admob": {"total", "app", "mediation"},
}
LABELS = {
    "ga4": "Google Analytics 4",
    "realtime": "GA4 Realtime",
    "ads": "Google Ads",
    "admob": "AdMob Network",
}


class Plan(Strict):
    tool: Source
    metric: Literal[
        "users",
        "new_users",
        "total_users",
        "engaged_sessions",
        "engagement_rate",
        "events",
        "sessions",
        "key_events",
        "revenue",
        "spend",
        "campaigns",
        "clicks",
        "impressions",
        "ctr",
        "cpc",
        "conversions",
        "conversion_rate",
        "interactions",
        "ad_requests",
        "matched_requests",
        "match_rate",
        "impression_ctr",
        "ecpm",
        "ad_load_latency",
    ] = "revenue"
    group: Literal[
        "app", "campaign", "total", "mediation", "event", "screen", "version"
    ] = "total"
    action: Literal["summary", "rank", "trend", "anomaly", "funnel"] = "summary"
    period: Literal[
        "today",
        "yesterday",
        "last7",
        "rolling",
        "last28",
        "last30",
        "this_week",
        "last_week",
        "this_month",
        "last_month",
        "custom",
        "now",
    ] = "last7"
    days: int = Field(default=0, ge=0, le=366)
    start: str = ""
    end: str = ""
    compare: Literal["none", "previous", "week", "month", "custom"] = "none"
    compare_start: str = ""
    compare_end: str = ""
    account: str = Field(default="", max_length=150)
    match: str = Field(default="", max_length=180)
    language: str = Field(default="en", pattern="^[a-z]{2,3}$")
    limit: int = Field(default=10, ge=1, le=100)
    order: Literal["high", "low"] = "high"
    # GA4 only, "field=value" with an allowlisted field, e.g.
    # "appVersion=1.55" or "eventName=Splash_Launch" or
    # "customEvent:sound_name=air_horn". Validated in check() below;
    # the model can never inject an arbitrary GA4 dimension/filter.
    dimension_filter: str = Field(default="", max_length=220)
    # Ordered GA4 event/screen names for action="funnel",
    # e.g. ["SplashActivity", "LanguageActivity", "MainLandingActivity"].
    steps: list[str] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def check(self):
        if self.tool == "clarify":
            return self
        if self.metric not in METRICS[self.tool] or self.group not in GROUPS[self.tool]:
            raise ValueError("Unsupported metric or group")
        if self.match and self.group == "total":
            raise ValueError("Choose an entity group")
        if self.group == "total" and self.action == "rank":
            raise ValueError("Choose an entity group")
        if self.dimension_filter:
            if self.tool != "ga4":
                raise ValueError("Dimension filters are GA4 only")
            field, sep, value = self.dimension_filter.partition("=")
            allowed = {
                "eventName",
                "unifiedScreenClass",
                "unifiedScreenName",
                "appVersion",
                "platform",
                "country",
            }
            if not sep or not value or "=" in value:
                raise ValueError("Use dimension_filter as field=value")
            if field not in allowed and not re.fullmatch(
                r"custom(Event|User):[A-Za-z0-9_]{1,40}", field
            ):
                raise ValueError("Unsupported GA4 filter field")
        if self.action == "funnel":
            if self.tool != "ga4" or self.group not in ("event", "screen"):
                raise ValueError("Funnels are GA4 event/screen only")
            steps = [s.strip() for s in self.steps if s and s.strip()]
            if len(steps) < 2 or len(set(steps)) != len(steps):
                raise ValueError("A funnel needs at least two distinct steps")
            if any(len(s) > 100 for s in steps):
                raise ValueError("Funnel step names are too long")
            self.steps = steps
        elif self.steps:
            raise ValueError("Steps are only used by funnel plans")
        if (self.period == "rolling") != bool(self.days):
            raise ValueError("A rolling period requires a day count")
        if self.tool == "realtime":
            if (
                self.period != "now"
                or self.compare != "none"
                or self.action != "summary"
            ):
                raise ValueError("Realtime supports a current snapshot only")
        elif self.period == "now":
            raise ValueError("Use a completed reporting period")
        for mode, a, b in [
            (self.period, self.start, self.end),
            (self.compare, self.compare_start, self.compare_end),
        ]:
            if mode == "custom":
                parse_range(a, b)
            elif a or b:
                raise ValueError("Unexpected dates")
        return self


class Resource(Strict):
    owner: str
    source: Literal["ga4", "admob", "ads"]
    id: str = Field(pattern=r"^(pub-[0-9]{16}|[0-9]{1,20})$")
    name: str
    zone: str
    currency: str = Field(pattern="^[A-Z]{3}$")
    manager: str = Field(default="", pattern=r"^([0-9]{1,20})?$")

    @property
    def key(self):
        return f"{self.owner}:{self.source}:{self.id}"


def parse_range(a, b):
    if not all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", x) for x in (a, b)):
        raise ValueError("Use ISO dates")
    start, end = date.fromisoformat(a), date.fromisoformat(b)
    if start.year < 2000 or not 0 <= (end - start).days < 366:
        raise ValueError("Use 1–366 days")
    return start, end


DAY = timedelta(days=1)


def periods(p: Plan, zone: str, today=None):
    if p.tool == "realtime":
        return None, None
    today = today or datetime.now(ZoneInfo(zone)).date()
    first = today.replace(day=1)
    mon = today - today.weekday() * DAY
    last = first - DAY
    if p.period == "custom":
        a, b = parse_range(p.start, p.end)
    elif p.period == "rolling":
        a, b = today - p.days * DAY, today - DAY
    elif p.period in ("last7", "last28", "last30"):
        a, b = today - int(p.period[4:]) * DAY, today - DAY
    else:
        a, b = {
            "today": (today, today),
            "yesterday": (today - DAY, today - DAY),
            "this_week": (mon, today),
            "last_week": (mon - 7 * DAY, mon - DAY),
            "this_month": (first, today),
            "last_month": (last.replace(day=1), last),
        }[p.period]
    if b > today:
        raise Problem(
            "Future dates are not reportable in the selected account time zone."
        )
    prior = None
    if p.compare == "custom":
        prior = parse_range(p.compare_start, p.compare_end)
    if p.compare == "previous":
        prior = (a - (b - a) - DAY, a - DAY)
    if p.compare == "week":
        prior = (a - 7 * DAY, b - 7 * DAY)
    if p.compare == "month":

        def shift(d):
            last = d.replace(day=1) - DAY
            return last.replace(day=min(d.day, last.day))

        prior = (shift(a), shift(b))
        if a.day == 1 and (b + DAY).day == 1:
            prior = (prior[0], b.replace(day=1) - DAY)
    if prior and prior[1] > today:
        raise Problem("Comparison includes future dates.")
    return (a, b), prior
