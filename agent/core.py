"""Data contracts shared by the model, UI and report engine."""

import json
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
    model: str = Field(default="Qwen/Qwen4-35B-A3B", pattern=r"^[a-zA-Z0-9._:/-]{1,120}$")
    threads: int = Field(default=4, ge=1, le=12)
    whisper: str = Field(default="openai/whisper-large-v3-turbo", pattern=r"^[a-zA-Z0-9._/-]{1,160}$")
    tts_model: str = Field(default="hexgrad/Kokoro-82M", pattern=r"^[a-zA-Z0-9._/-]{1,160}$")
    tts_voice: str = Field(default="af_heart", pattern=r"^[a-zA-Z0-9_/-]{1,80}$")
    ads_version: str = Field(default="v26", pattern=r"^v[1-9][0-9]$")
    voices: dict[str, str] = {}
    publishers: list[str] = Field(default=[], max_length=30)
    prefetch_interval_minutes: int = Field(default=0, ge=0, le=1440)
    prefetch_ttl_seconds: int = Field(default=1800, ge=300, le=86400)

    @model_validator(mode="after")
    def safety(self):
        if any(not re.fullmatch(r"pub-\d{16}", p) for p in self.publishers):
            raise ValueError("Invalid publisher ID")
        return self


def settings():
    path = HOME / "config.json"
    raw = json.loads(
        path.read_text("utf-8") if path.exists()
        else (ROOT / "config.example.json").read_text("utf-8")
    )
    # Migrate configurations created by the previous local-Ollama release.
    if "/" not in str(raw.get("model", "")):
        raw["model"] = "Qwen/Qwen4-35B-A3B"
    if "/" not in str(raw.get("whisper", "")):
        raw["whisper"] = "openai/whisper-large-v3-turbo"
    raw.setdefault("tts_model", "hexgrad/Kokoro-82M")
    raw.setdefault("tts_voice", "af_heart")
    return Settings.model_validate(raw)


Source = Literal["ga4", "realtime", "admob", "ads", "clarify"]
METRICS = {
    "ga4": ("users", "events", "sessions", "key_events", "revenue"),
    "realtime": ("users", "events"),
    "ads": (
        "spend",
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
    "ga4": {"total", "app", "campaign"},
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
        "events",
        "sessions",
        "key_events",
        "revenue",
        "spend",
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
    group: Literal["app", "campaign", "total", "mediation"] = "total"
    action: Literal["summary", "rank", "trend", "anomaly"] = "summary"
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
