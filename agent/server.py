"""Single-user loopback server with a user-local report cache; no chat/audio persistence."""

import re
import hmac
import logging
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import webbrowser

import httpx
import uvicorn
from fastapi import FastAPI, Request, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.responses import (
    FileResponse,
    StreamingResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from .conversation import ALL, request_plan, message, resolve_entity_aliases, counter_question
from .evidence import verify_answer
from .auth import OAuth
from .core import ORIGIN, ROOT, Plan, Problem, Strict, settings, LABELS, METRICS
from .google import Google
from .language import WORDS
from .planner import Planner, Registry
from .planner import detect
from .dialogue import Dialogue
from .cache import ReportCache
from .portfolio import report_portfolio, report_cross_source, _run_portfolio_resource
from .inventory import InventoryStore
from .catalog import AccountCatalog
from .reports import Reports
from .speech import Piper, Whisper
from .realtime import VoiceSessions
from .prefetch import PrefetchScheduler
from .slots import has_period_mention, extract_slots
from .field_catalog import CatalogStore
from .query.spec import QuerySpec
from .query.validate import validate_query
from .query.execute import QueryExecutor
from .intelligence.graph import ReportGraph
from .intelligence.multi_graph import AnalyticsGraph
from .intelligence.semantic_registry import is_compound_question, infer_source_hint

logger = logging.getLogger(__name__)


def add_default_period_note(result, question, plan):
    if (
        not question
        or plan.period != "last7"
        or plan.metric == "campaigns"
        or has_period_mention(question)
    ):
        return result
    notes = {
        "en": "No period was specified, so I used the last 7 days. Ask for another period to change it.",
        "ur": "مدت نہیں بتائی گئی، اس لیے پچھلے 7 دن استعمال کیے گئے۔ مدت بدلنے کے لیے دوسری مدت بتائیں۔",
        "pa": "ਮਿਆਦ ਨਹੀਂ ਦੱਸੀ ਗਈ, ਇਸ ਲਈ ਪਿਛਲੇ 7 ਦਿਨ ਵਰਤੇ ਹਨ। ਬਦਲਣ ਲਈ ਹੋਰ ਮਿਆਦ ਦੱਸੋ।",
    }
    note = notes.get(plan.language, notes["en"])
    result.setdefault("warnings", []).append(note)
    result["answer"] = (result.get("answer", "") + " " + note).strip()
    return result


class Ask(Strict):
    question: str = Field(default="", max_length=1200)
    scope: str = Field(default="", max_length=150)
    session: str = Field(default="main", pattern=r"^[a-zA-Z0-9-]{1,60}$")
    language: str = Field(default="", pattern=r"^([a-z]{2,3})?$")
    plan: Plan | None = None


class DesktopClient(Strict):
    client_id: str = Field(
        pattern=r"^[a-zA-Z0-9._-]+\.apps\.googleusercontent\.com$", max_length=300
    )
    client_secret: str = Field(min_length=1, max_length=500)


class Remove(Strict):
    owner: str = Field(pattern="^[a-f0-9]{64}$")
    revoke: bool


class CatalogUpdate(Strict):
    aliases: dict[str, dict[str, str]] = Field(default_factory=dict)
    groups: dict[str, list[str]] = Field(default_factory=dict)


class Say(Strict):
    language: str = Field(pattern="^[a-z]{2,3}$")
    text: str = Field(min_length=1, max_length=800)


class QueryRequest(Strict):
    question: str = Field(default="", max_length=1200)
    spec: dict | None = None
    scope: str = Field(default="", max_length=150)


def resolve_account_followup(answer, resources):
    """Resolve spoken account clarification without guessing ambiguous names."""
    import re

    text = re.sub(r"[!?.,؛،]", " ", str(answer).casefold())
    text = " ".join(text.split())
    all_phrases = (
        "all accounts",
        "all account",
        "all",
        "sab accounts",
        "sab account",
        "tamam accounts",
        "tamam account",
        "saray accounts",
        "sari accounts",
        "سب اکاؤنٹس",
        "تمام اکاؤنٹس",
        "سارے اکاؤنٹس",
        "ساری اکاؤنٹس",
        "سب",
        "تمام",
        "سارے",
        "ساری",
        "ਸਾਰੇ ਖਾਤੇ",
        "ਸਭ ਖਾਤੇ",
    )
    if text in all_phrases:
        return "__all__"

    ordinals = {
        1: ("first", "1st", "pehla", "pahla", "پہلا", "پہلی", "پہلے", "ਪਹਿਲਾ", "ਪਹਿਲੀ"),
        2: (
            "second",
            "2nd",
            "doosra",
            "dusra",
            "dosra",
            "دوسرا",
            "دوسری",
            "دوسرے",
            "ਦੂਜਾ",
            "ਦੂਜੀ",
        ),
        3: ("third", "3rd", "teesra", "tisra", "تیسرا", "تیسری", "ਤੀਜਾ", "ਤੀਜੀ"),
        4: ("fourth", "4th", "chautha", "چوتھا", "چوتھی", "ਚੌਥਾ"),
        5: ("fifth", "5th", "panchwa", "پانچواں", "ਪੰਜਵਾਂ"),
    }
    exact = [
        r for r in resources if answer.strip().casefold() in (r.name.casefold(), r.id)
    ]
    if exact:
        return exact[0].key if len(exact) == 1 else None
    for index, words in ordinals.items():
        if any(
            (
                re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text)
                if re.fullmatch(r"[a-z0-9]+", word)
                else word in text
            )
            for word in words
        ):
            if index <= len(resources):
                return resources[index - 1].key
            return None
    if re.fullmatch(r"(?:the )?\d+(?:st|nd|rd|th)?(?: one| account)?", text):
        index = int(re.search(r"\d+", text).group())
        if 1 <= index <= len(resources):
            return resources[index - 1].key
        return None

    return None


class Service:
    def __init__(self, cfg, auth=None):
        self.cfg = cfg
        self.auth = auth or OAuth()
        self.google = Google(self.auth, cfg)
        self.planner = Planner(cfg)
        self.stt = Whisper(cfg)
        self.tts = Piper(cfg)
        self.registry = Registry()
        self.dialogue = Dialogue()
        self.cache = ReportCache()
        self.voice = VoiceSessions()
        self.prefetch_ttl = cfg.prefetch_ttl_seconds
        readers = Reports(self.google)
        for name in ("admob", "ads", "ga4", "realtime"):
            self.registry.register(name, getattr(readers, name))
        self.inventory_store = InventoryStore()
        self.inventory = self.inventory_store.load(self.auth.vault.ids())
        self._refresh_hotwords()
        self.catalog = AccountCatalog()
        self.field_catalog = CatalogStore()
        self.query_executor = QueryExecutor(self.google)
        self.report_graph = ReportGraph()
        self.analytics_graph = AnalyticsGraph()
        self.errors = {}
        self.context = {}
        # Bounded in-memory chat history per session (never persisted):
        # session -> [(timestamp, [{"role","content"}, ...]), ...]
        self.chat_history = {}
        self.notice = ""
        self.lock = threading.RLock()
        self.discovery_lock = threading.Lock()
        self.refreshing = False
        self.launch = secrets.token_urlsafe(32)
        self.cookie = secrets.token_urlsafe(32)
        self.timing_lock = threading.Lock()
        self.timings = {}
        # Start after all service locks and state have been initialized.
        self.prefetch = PrefetchScheduler(self, cfg.prefetch_interval_minutes)
        self.warmup_thread = threading.Thread(
            target=self._warmup_models, name="voice-agent-model-warmup", daemon=True
        )
        self.warmup_thread.start()

    def _warmup_models(self):
        """Warm local inference models once, outside the request/voice-session path."""
        try:
            self.planner.warmup()
        except Exception:
            logger.warning("Ollama warmup failed; it will retry during the first request.")
        try:
            if self.stt.warmup():
                logger.info("Local Whisper model warmed and ready.")
        except Exception:
            logger.warning("Local Whisper warmup failed; it will load on first use.")

    def _refresh_hotwords(self):
        names = [r.name for r in self.inventory]
        names += list(getattr(self.cfg, "entity_aliases", {}).keys())
        names += list(getattr(self.cfg, "entity_aliases", {}).values())
        try:
            self.stt.hotwords = [n for n in dict.fromkeys(names) if n][:40]
        except Exception:
            pass

    def accounts(self):
        profiles = []
        with self.lock:
            for key in self.auth.vault.ids():
                profiles.append(
                    {
                        "owner": key,
                        "name": self.auth.vault.get(key)["email"],
                        "issues": self.errors.get(key, []),
                    }
                )
            return {
                "identities": profiles,
                "resources": [
                    {**r.model_dump(exclude={"manager"}), "key": r.key}
                    for r in self.inventory
                ],
                "notice": self.notice,
                "oauth": bool(self.auth.vault.get("client")),
                "refreshing": self.refreshing,
                "catalog": self.catalog.public(),
            }

    def record_timing(self, stage, elapsed_ms):
        with self.timing_lock:
            samples = self.timings.setdefault(stage, [])
            samples.append(round(float(elapsed_ms), 1))
            del samples[:-100]

    def timing_summary(self):
        with self.timing_lock:
            return {
                name: {
                    "last_ms": values[-1],
                    "average_ms": round(sum(values) / len(values), 1),
                    "samples": len(values),
                }
                for name, values in self.timings.items()
                if values
            }

    def refresh(self, only=None):
        with self.discovery_lock:
            self.refreshing = True
            try:
                return self._discover(only)
            finally:
                self.refreshing = False

    def discover_async(self, owner):
        def worker():
            try:
                self.refresh(owner)
                self.notice = "Google discovery complete. Review access below."
            except Exception:
                self.notice = "Discovery failed. Select Refresh to retry."

        self.notice = "Discovering reporting accounts…"
        threading.Thread(target=worker, name="google-discovery", daemon=True).start()

    def _discover(self, only):
        owners = [
            owner for owner in self.auth.vault.ids() if only is None or only == owner
        ]
        found, errors = [], {}
        with ThreadPoolExecutor(max_workers=min(4, max(1, len(owners)))) as pool:
            jobs = {pool.submit(self.google.discover, owner): owner for owner in owners}
            for job in as_completed(jobs):
                owner = jobs[job]
                try:
                    items, issues = job.result()
                    found.extend(items)
                    errors[owner] = issues
                except Exception:
                    errors[owner] = [
                        "Google discovery failed. Check permissions and retry."
                    ]
        with self.lock:
            remaining = set(self.auth.vault.ids())
            if only:
                found.extend(r for r in self.inventory if r.owner != only)
                errors = {**self.errors, **errors}
            found = sorted(
                (r for r in found if r.owner in remaining),
                key=lambda r: (r.source, r.name.casefold(), r.key),
            )
            self.inventory = found
            self._refresh_hotwords()
            self.errors = errors
            self.notice = ""
            self.inventory_store.save(found)
            for resource in found:
                try:
                    if resource.source == "ga4":
                        metadata = self.google.ga4_metadata(resource.owner, resource.id)
                        fields = []
                        for item in metadata.get("metrics", []):
                            fields.append({
                                "api_name": item.get("apiName"),
                                "display_name": item.get("uiName", item.get("apiName", "")),
                                "description": item.get("description", ""),
                                "kind": "metric",
                                "type": item.get("type", ""),
                            })
                        for item in metadata.get("dimensions", []):
                            fields.append({
                                "api_name": item.get("apiName"),
                                "display_name": item.get("uiName", item.get("apiName", "")),
                                "description": item.get("description", ""),
                                "kind": "dimension",
                                "type": item.get("type", ""),
                            })
                        if fields:
                            self.field_catalog.replace("ga4", resource.id, fields)
                            self.field_catalog.replace("realtime", resource.id, fields)
                    elif resource.source == "ads":
                        field_rows = self.google.ads_fields(resource.owner, resource.id, resource.manager)
                        fields = []
                        for item in field_rows:
                            name = item.get("name")
                            if not name:
                                continue
                            fields.append({
                                "api_name": name,
                                "display_name": name,
                                "description": item.get("description", ""),
                                "kind": "metric" if name.startswith("metrics.") else "dimension",
                                "filterable": item.get("isFilterable", False),
                                "sortable": item.get("isSortable", False),
                                "compatible_with": item.get("selectableWith", []),
                            })
                        if fields:
                            self.field_catalog.replace("ads", resource.id, fields)
                    elif resource.source == "admob":
                        import json
                        static = json.loads((ROOT / "agent" / "admob_fields.json").read_text("utf-8"))
                        fields = []
                        for report_name in ("network", "mediation"):
                            for name in static[report_name]["dimensions"]:
                                fields.append({"api_name": name, "display_name": name, "kind": "dimension"})
                            for name in static[report_name]["metrics"]:
                                fields.append({"api_name": name, "display_name": name, "kind": "metric"})
                        self.field_catalog.replace("admob", resource.id, fields)
                except Exception:
                    logger.exception(
                        "Field catalog refresh failed for %s resource %s",
                        resource.source,
                        resource.id,
                    )
            # A temporary API outage must not delete aliases and groups.
            if not only and not any(errors.values()):
                self.catalog.prune(found)
            return self.accounts()

    def run_analytics_request(self, request, options, current, scope, allow_many=False):
        """Resolve every task against the caller's authorized inventory before execution."""
        resources_by_source = {}
        for task in request.tasks:
            plan = task.plan
            source = "ga4" if plan.tool == "realtime" else plan.tool
            if current and current.source != source:
                raise Problem(
                    "This multi-source question conflicts with the selected account. Switch the account picker to Auto."
                )
            candidates = [r for r in options if r.source == source]
            if plan.account:
                needle = plan.account.casefold()
                exact = [r for r in candidates if needle in (r.name.casefold(), r.id)]
                matches = exact or [
                    r for r in candidates if needle in r.name.casefold()
                ]
                if len(matches) != 1:
                    raise Problem(
                        "The named account did not resolve to exactly one authorized resource. Select it in the account picker."
                    )
                candidates = matches
            if not candidates:
                raise Problem(
                    f"No authorized {source} account is available for this task. Check Google Accounts."
                )
            if len(candidates) > 1 and not allow_many:
                raise Problem(
                    f"More than one {source} account matches. Select a specific account or explicitly choose All accounts."
                )
            if source in resources_by_source:
                existing = {r.key for r in resources_by_source[source]}
                incoming = {r.key for r in candidates}
                if existing != incoming:
                    raise Problem("Tasks for the same source resolved to different accounts.")
            else:
                resources_by_source[source] = candidates
        try:
            return self.analytics_graph.run(
                request,
                resources_by_source,
                self.registry,
                cache=self.cache,
                ttl=self.prefetch_ttl,
            )
        except Problem:
            raise
        except (ValueError, KeyError, IndexError, ArithmeticError, TypeError):
            raise Problem(
                "Google returned incomplete fields for one of the requested metrics. Check account permissions and date ranges."
            ) from None

    def ask(self, a):
        started = time.perf_counter()
        if bool(a.plan) == bool(a.question):
            raise Problem("Send either a question or a report selection.")
        with self.lock:
            resources = list(self.inventory)
            self.context = {
                k: v for k, v in self.context.items() if v[0] + 1800 > time.monotonic()
            }
            last = self.context.get(a.session)
        scope = a.scope
        group = self.catalog.resources_for_group(scope, resources)
        if group and len(group) != len(
            self.catalog.load()["groups"].get(scope[6:], [])
        ):
            raise Problem(
                "Some group members are unavailable. Refresh access before reporting on this group."
            )
        current = next((r for r in resources if r.key == scope), None)
        if scope and scope != "__all__" and not current and not group:
            raise Problem("Selection is stale. Refresh Google Accounts.")
        previous = last[1] if last and (not scope or scope == last[2]) else None
        previous_multi = (
            previous.get("_analytics_request")
            if isinstance(previous, dict) else None
        )
        if previous_multi:
            previous = None
            if not scope and last:
                scope = last[2]
            # Restore the exact account/group scope associated with the prior
            # multi-task request before resolving its follow-up.
            current = next((r for r in resources if r.key == scope), None)
            group = self.catalog.resources_for_group(scope, resources)
            if scope and scope != "__all__" and not current and not group:
                raise Problem("The previous account selection is no longer available. Select it again.")
            if group and len(group) != len(
                self.catalog.load()["groups"].get(scope[6:], [])
            ):
                raise Problem("Some previous group members are unavailable. Refresh access before continuing.")
        question = a.question
        pending = self.dialogue.state(a.session)
        p = a.plan
        if p is None and pending.pending:
            slot = pending.pending
            if slot == "account":
                # Resume a validated plan. Never ask a model to reinterpret an account choice.
                by_key = {r.key: r for r in resources}
                candidates = [by_key[k] for k in pending.slots["keys"] if k in by_key]
                if len(candidates) != len(pending.slots["keys"]):
                    self.dialogue.clear(a.session)
                    raise Problem(
                        "Available accounts changed. Please send your question again."
                    )
                answer = (
                    scope
                    if scope in pending.slots["keys"]
                    else resolve_account_followup(question, candidates)
                )
                if scope == "__all__" and pending.plan.get("tool") != "realtime":
                    answer = scope
                if answer:
                    scope = answer
                    p = Plan.model_validate(pending.plan)
                    question = pending.original
                    group = []
                elif not extract_slots(question)["metric"]:
                    return self.account_choices(
                        a,
                        pending.original,
                        Plan.model_validate(pending.plan),
                        candidates,
                    )
            elif slot in ("source", "period", "metric"):
                hint = extract_slots(question)
                if hint.get(slot) and (slot == "metric" or not hint["metric"]):
                    question = pending.original + " " + question
            self.dialogue.clear(a.session)
        if p is None:
            if (
                not scope
                and last
                and last[2] == "__all__"
                and not extract_slots(question)["metric"]
                and extract_slots(question)["period"]
            ):
                scope = "__all__"
            if ALL.search(question):
                if current:
                    return message(
                        "Switch to All accounts or Auto to include other accounts.",
                        "en",
                    )
                if not group:
                    scope = "__all__"
            routed, _alias_hits = resolve_entity_aliases(
                question, getattr(self.cfg, "entity_aliases", {})
            )
            addresses = re.findall(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", question)
            if addresses:
                if len(addresses) != 1 or scope == "__all__" or group:
                    raise Problem("Choose a single email or use the account picker.")
                owners = [
                    key
                    for key in self.auth.vault.ids()
                    if self.auth.vault.get(key)["email"].casefold()
                    == addresses[0].casefold()
                ]
                if len(owners) != 1 or (current and current.owner != owners[0]):
                    raise Problem(
                        "That email is not available in this selection. Check Google Accounts."
                    )
                resources = [r for r in resources if r.owner == owners[0]]
                if not resources:
                    raise Problem(
                        "No reporting resources are available for that email. Check Google Accounts."
                    )
                routed = question.replace(addresses[0], "")
                if not current:
                    previous = None
            alias = self.catalog.match_alias(
                routed, a.language or detect(routed), resources
            )
            if alias:
                if scope and alias.key != scope:
                    raise Problem(
                        "The named account conflicts with your selection. Switch accounts or use Auto."
                    )
                current, scope = alias, alias.key
                for name in self.catalog.load()["aliases"][alias.key].values():
                    routed = re.sub(
                        r"(?<!\w)" + re.escape(name) + r"(?!\w)", "", routed, flags=re.I
                    )
            hints = extract_slots(routed)
            if (
                current
                and hints["source"]
                and current.source != hints["source"]
                and not (
                    current.source == "ga4"
                    and hints["source"] == "ads"
                    and "google ads" not in routed.casefold()
                    and hints["group"] == "campaign"
                )
            ):
                return message(
                    "This request names another source. Change the account picker to Auto or select that source.",
                    "en",
                )
            options = group or ([current] if current else resources)
            if not current and not group:
                cq = counter_question(
                    routed,
                    options,
                    getattr(self.cfg, "entity_aliases", {}),
                    language=a.language or detect(routed),
                )
                if cq:
                    self.dialogue.begin(a.session, routed)
                    return self.dialogue.clarify(
                        a.session,
                        cq["slot"],
                        a.language or detect(routed),
                        cq["choices"],
                        question=cq["question"],
                    )
            hints_for_followup = extract_slots(routed)
            multi_followup = bool(
                previous_multi
                and len(routed.split()) <= 8
                and not hints_for_followup["metric"]
                and not hints_for_followup["source"]
            )
            source_hint = current.source if current else infer_source_hint(
                routed, {resource.source for resource in options}
            )
            if is_compound_question(routed, source_hint, {resource.source for resource in options}) or multi_followup:
                request = self.planner.plan_analytics(
                    routed,
                    previous_multi if multi_followup else None,
                    source_hint,
                    a.language,
                    {resource.source for resource in options},
                )
                result = self.run_analytics_request(
                    request,
                    options,
                    current,
                    scope,
                    allow_many=(scope == "__all__" or bool(group)),
                )
                with self.lock:
                    self.context[a.session] = (
                        time.monotonic(),
                        {"_analytics_request": request.model_dump()},
                        scope,
                    )
                    if len(self.context) > 40:
                        self.context.pop(next(iter(self.context)))
                return result
            history = [
                entry
                for _ts, entries in self.chat_history.get(a.session, [])
                for entry in entries
            ][-8:]
            p = request_plan(
                self,
                routed,
                previous,
                current.source if current else "",
                a.language,
                options,
                history=history,
            )
            if isinstance(p, dict):
                self._remember_chat(a.session, question, p.get("answer", ""))
                return p
        self.record_timing("routing", (time.perf_counter() - started) * 1000)
        if not resources:
            if not self.auth.vault.ids():
                return message(
                    "Connect a Google account to read private reports. Open Google Accounts and choose Sign in with Google.",
                    "en",
                )
            return message(
                "Google is connected but no reporting resources are available yet. Check discovery and permissions under Google Accounts.",
                "en",
            )
        if p.tool == "clarify":
            hints = extract_slots(question)
            metric = hints["metric"]
            choices = list(
                dict.fromkeys(
                    r.source for r in group or resources if metric in METRICS[r.source]
                )
            )
            if not hints["source"] and not current and len(choices) > 1:
                self.dialogue.begin(a.session, question)
                reply = self.dialogue.clarify(
                    a.session,
                    "source",
                    p.language,
                    [
                        {
                            "label": LABELS[x],
                            "value": {
                                "ga4": "GA4",
                                "admob": "AdMob",
                                "ads": "Google Ads",
                            }[x],
                        }
                        for x in choices
                    ],
                )
                reply["question"] = {
                    "ur": "کون سا ذریعہ استعمال کروں؟",
                    "pa": "ਕਿਹੜਾ ਸਰੋਤ ਵਰਤਾਂ?",
                }.get(p.language, "Which data source should I use?")
                return reply
            if hints["period_ambiguous"] or (
                metric and hints["period_mentioned"] and not hints["period"]
            ):
                clean = re.sub(r"(?i)\b(?:last \d+ days?|کل)\b", "", question)
                self.dialogue.begin(a.session, clean)
                return self.dialogue.clarify(
                    a.session,
                    "period",
                    p.language,
                    [
                        {"label": "Yesterday", "value": "yesterday"},
                        {"label": "Last 7 days", "value": "last 7 days"},
                        {"label": "Last 28 days", "value": "last 28 days"},
                        {"label": "This month", "value": "this month"},
                    ],
                    question="For which period?",
                )
            if not metric:
                self.dialogue.begin(a.session, question)
                return self.dialogue.clarify(
                    a.session,
                    "metric",
                    p.language,
                    [
                        {"label": "Active users (GA4)", "value": "GA4 active users"},
                        {"label": "Earnings (AdMob)", "value": "AdMob earnings"},
                        {"label": "Spend (Google Ads)", "value": "Google Ads spend"},
                        {"label": "Sessions (GA4)", "value": "GA4 sessions"},
                    ],
                    question="What should I check first?",
                )
            return message(
                "I couldn't verify this request against the available report fields. Please specify a single metric, source and period.",
                "en",
            )
        source = "ga4" if p.tool == "realtime" else p.tool
        if (
            not scope
            and previous
            and not p.account
            and previous["tool"] == p.tool
            and last[2] != "__all__"
        ):
            scope = last[2]
        multi = scope == "__all__" or bool(group)
        pool = group or resources
        choices = [
            r
            for r in pool
            if r.source == source and (multi or not scope or r.key == scope)
        ]
        if p.account:
            needle = p.account.casefold()
            exact = [r for r in choices if needle in (r.name.casefold(), r.id)]
            choices = exact or [r for r in choices if needle in r.name.casefold()]
            if not choices:
                raise Problem(
                    "No matching authorized account. Choose the account in the picker."
                )
            if multi:
                raise Problem("Choose either a named account or an account group.")
        cross = multi and bool(a.plan) and scope == "__all__"
        if not choices and not cross:
            details = []
            if source == "ads":
                owners = {r.owner for r in pool} or set(self.auth.vault.ids())
                details = [
                    issue
                    for owner in owners
                    for issue in self.errors.get(owner, [])
                    if "ads" in issue.casefold()
                ]
            reason = (
                " Ads discovery reported: " + " | ".join(details[:3])
                if details
                else (
                    " Google did not discover an enabled Ads customer for this identity. "
                    "Check that the Google Ads API is enabled, the OAuth account has Ads access, "
                    "and the Cloud project has the required Google Ads API access level."
                    if source == "ads"
                    else ""
                )
            )
            raise Problem(
                f"No accessible {LABELS[source]} resource in this selection. Check Google Accounts for permission details or change the picker.{reason}"
            )
        if len(choices) > 1 and not multi:
            return self.account_choices(a, question, p, choices)
        report_started = time.perf_counter()
        selected = pool if cross else choices
        if multi and p.tool == "realtime" and len(selected) > 1:
            return self.account_choices(a, question, p, selected, allow_all=False)
        if cross:
            result = report_cross_source(self.registry, selected, p, cache=self.cache)
        elif multi and p.tool != "realtime":
            result = report_portfolio(self.registry, p, selected, cache=self.cache)
        else:
            r = choices[0]
            scope = r.key
            try:
                result = self.report_graph.run(
                    p,
                    r,
                    self.registry,
                    None if p.tool == "realtime" else self.cache,
                    60 if p.period in ("today", "this_week", "this_month") else 1800,
                    (self.auth.vault.get(r.owner) or {}).get("email", ""),
                )
            except (ValueError, KeyError, IndexError, ArithmeticError, TypeError):
                raise Problem(
                    "Google returned incomplete fields. Check metric permissions and the date range."
                ) from None
        self.record_timing("report", (time.perf_counter() - report_started) * 1000)
        self.record_timing("total", (time.perf_counter() - started) * 1000)
        with self.lock:
            if any(r not in self.inventory for r in selected):
                raise Problem("Account selection changed during this request. Retry.")
            if a.question:
                self.context[a.session] = (time.monotonic(), p.model_dump(), scope)
                if len(self.context) > 40:
                    self.context.pop(next(iter(self.context)))
                self.dialogue.clear(a.session)
        result = verify_answer(add_default_period_note(result, question, p))
        if isinstance(result, dict) and result.get("answer"):
            followups = []
            if p.compare == "none" and p.period not in ("today", "now"):
                followups.append("Compare with the previous period")
            if p.tool == "ga4" and p.group == "total":
                followups.append("Break down by app version")
                followups.append("Top events")
            if p.tool == "admob" and p.group == "total":
                followups.append("Rank apps by earnings")
            if p.period != "yesterday":
                followups.append("And yesterday?")
            result["followups"] = followups[:3]
        if a.question:
            self._remember_chat(a.session, question, result.get("answer", ""))
        return result

    def _remember_chat(self, session, question, answer):
        if not question or not answer:
            return
        now = time.monotonic()
        turns = [
            (ts, entries)
            for ts, entries in self.chat_history.get(session, [])
            if ts + 1800 > now
        ]
        turns.append(
            (
                now,
                [
                    {"role": "user", "content": str(question)[:600]},
                    {"role": "assistant", "content": str(answer)[:600]},
                ],
            )
        )
        self.chat_history[session] = turns[-6:]
        if len(self.chat_history) > 40:
            self.chat_history.pop(next(iter(self.chat_history)))

    def account_choices(self, a, question, plan, resources, allow_all=True):
        state = self.dialogue.begin(a.session, question, plan.model_dump())
        state.slots["keys"] = [r.key for r in resources]
        choices = [
            {
                "label": f"{r.name} · {r.id} · {self.auth.vault.get(r.owner)['email']}",
                "value": r.key,
            }
            for r in resources
        ]
        if allow_all:
            choices.append({"label": "All matching accounts", "value": "__all__"})
        reply = self.dialogue.clarify(a.session, "account", plan.language, choices)
        if not allow_all:
            reply["question"] = (
                "Which GA4 property should I check for realtime activity?"
            )
        reply["resume_question"] = question
        return reply


def create(s):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def fail(msg, status=400):
        return JSONResponse({"error": msg}, status_code=status)

    @app.middleware("http")
    async def guard(req: Request, call_next):
        host = req.headers.get("host")
        path = req.url.path
        if host != ORIGIN.split("//")[1]:
            return fail("Invalid host.", 403)
        if path.startswith("/api/"):
            if (
                req.headers.get("origin", ORIGIN) != ORIGIN
                or req.headers.get("x-voice") != "1"
            ):
                return fail("Invalid origin.", 403)
            if path != "/api/unlock" and not hmac.compare_digest(
                req.cookies.get("va", "").encode(), s.cookie.encode()
            ):
                return fail(
                    "Session closed. Reopen the window from the startup console.", 401
                )
            limit = 2000000 if path == "/api/listen" else 20000
            length = req.headers.get("content-length", "0")
            if (
                not length.isdigit()
                or len(length) > 8
                or int(length) > limit
                or req.headers.get("transfer-encoding")
            ):
                return fail("Input too large.", 413)
        try:
            res = await call_next(req)
        except Exception:
            logger.exception("Unhandled request failure: %s %s", req.method, path)
            res = fail(
                "The request failed unexpectedly. The error was recorded in the local server console; retry after checking that message.",
                502,
            )
        res.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; connect-src 'self' ws://127.0.0.1:8765",
                "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
            }
        )
        return res

    @app.exception_handler(Problem)
    async def problem(req, exc):
        return fail(str(exc))

    @app.exception_handler(httpx.HTTPError)
    async def network(req, exc):
        return fail(
            "Network or OAuth service unavailable. Retry after checking connectivity.",
            502,
        )

    @app.exception_handler(RequestValidationError)
    async def invalid(req, exc):
        return fail(
            "Invalid report, date range or request format. Choose a supported combination.",
            422,
        )

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/unlock")
    def unlock(req: Request):
        with s.lock:
            if not s.launch or not hmac.compare_digest(
                req.headers.get("x-launch", "").encode(), s.launch.encode()
            ):
                return fail("Invalid launch link.", 403)
            s.launch = ""
        res = JSONResponse({"ok": True})
        res.set_cookie("va", s.cookie, path="/api", httponly=True, samesite="strict")
        return res

    @app.get("/api/status")
    def status():
        return {
            "model": s.cfg.model,
            "ollama": s.planner.status(),
            "whisper": s.cfg.whisper,
            "stt": s.stt.ready(),
            "silero_vad": (s.stt.path.parent / "silero_vad.onnx").is_file(),
            "voices": sorted(s.tts.available()),
            "languages": list(WORDS),
            "oauth": bool(s.auth.vault.get("client")),
            "version": s.cfg.ads_version,
            "cache": s.cache.stats(),
            "google_usage": s.google.usage(),
            "prefetch_enabled": s.prefetch.enabled,
            "prefetch_interval_minutes": s.prefetch.effective_interval_minutes,
            "prefetch_budget_daily": s.prefetch.DAILY_PREFETCH_BUDGET,
            "background_account_refresh_hours": (
                s.prefetch.inventory_refresh_seconds // 3600
            )
            if s.prefetch.enabled
            else 0,
            "timings": s.timing_summary(),
        }

    @app.get("/api/accounts")
    def accounts():
        return s.accounts()

    @app.get("/api/catalog")
    def get_catalog():
        return s.catalog.public()

    @app.post("/api/catalog")
    def save_catalog(data: CatalogUpdate):
        with s.lock:
            return s.catalog.save(data.aliases, data.groups, s.inventory)

    @app.post("/api/refresh")
    def refresh():
        s.refresh()
        return s.accounts()

    def configure_google(client: DesktopClient):
        with s.auth.lock:
            old = s.auth.vault.get("client")
            if s.auth.vault.ids() and old != client.model_dump():
                raise Problem(
                    "Disconnect all identities before changing the OAuth client."
                )
            s.auth.pending.clear()
            s.auth.vault.save("client", client.model_dump())
        return {"ok": True}

    @app.post("/api/connect")
    def connect():
        if not s.auth.vault.get("client"):
            from .setup import choose_desktop_client

            client = choose_desktop_client()
            if not client:
                return {"cancelled": True}
            try:
                configure_google(DesktopClient.model_validate(client))
            except ValueError:
                raise Problem(
                    "Select the JSON file for a Google Desktop OAuth client."
                ) from None
        s.notice = "Waiting for Google sign-in…"
        if not webbrowser.open(s.auth.start()):
            s.notice = "Could not open the browser. Set a default browser in Windows."
            raise Problem(s.notice)
        return {"ok": True}

    @app.post("/api/voice/offer")
    def voice_offer():
        """Loopback-only signaling offer; media remains in the existing local session."""
        return {
            "transport": "small-web-rtc-compatible",
            "fallback": "/api/voice",
            "iceServers": [],
        }

    @app.get("/")
    def root(req: Request):
        # Desktop OAuth uses the loopback root. Never serve the SPA at a code URL.
        if req.url.query:
            params = req.query_params
            try:
                owner = s.auth.finish(params.get("state", ""), params.get("code", ""))
                s.cache.clear()
                s.discover_async(owner)
                return RedirectResponse("/oauth/connected", 303)
            except Problem as e:
                s.notice = str(e)
            except Exception:
                s.notice = "Sign-in failed. Check consent, scopes and Desktop client, then try again."
            return RedirectResponse("/oauth/failed", 303)
        return FileResponse(ROOT / "frontend" / "dist" / "index.html")

    @app.get("/oauth/connected")
    def connected():
        from fastapi.responses import HTMLResponse

        return HTMLResponse("""<!doctype html><html lang="en"><meta charset="utf-8">
            <title>Google connected · Voice Agent</title>
            <style>body{background:#090d13;color:#e6f5f4;font:18px/1.6 system-ui;max-width:32rem;margin:18vh auto;padding:2rem}b{color:#62e9d4}p{color:#b1c8ce}</style>
            <b>Voice Agent</b><h1>Google connected</h1><p>Close this tab and return to Voice Agent. Your reporting accounts will appear automatically.</p></html>""")

    @app.get("/oauth/failed")
    def denied():
        return PlainTextResponse(
            "Sign-in failed or cancelled. Return to Google Accounts to try again.",
            status_code=400,
        )

    @app.post("/api/disconnect")
    def disconnect(a: Remove):
        with s.lock:
            s.auth.remove(a.owner, a.revoke)
            s.inventory = [r for r in s.inventory if r.owner != a.owner]
            s.inventory_store.save(s.inventory)
            s.catalog.prune(s.inventory)
            s.cache.clear()
            s.dialogue.sessions.clear()
            s.errors.pop(a.owner, None)
            s.context.clear()
            s.notice = ""
        return s.accounts()

    @app.post("/api/query")
    def query_api(a: QueryRequest):
        if a.question:
            return s.ask(Ask(question=a.question, scope=a.scope))
        if not a.spec:
            raise Problem("Send text or a query specification.")
        spec = QuerySpec.model_validate(a.spec)
        validate_query(spec, s.field_catalog)
        r = next(
            (
                item
                for item in s.inventory
                if item.source == spec.source
                and item.id == spec.resource
            ),
            None,
        )
        if not r:
            raise Problem("The selected reporting resource is unavailable.")
        manager = r.manager if spec.source == "ads" else ""
        return s.query_executor.execute(r.owner, spec, manager)

    @app.post("/api/converse-stream")
    def converse_stream(a: Ask):
        """Server-sent events: one event per spoken sentence.

        The frontend can start Piper playback on the first sentence
        while the model generates the rest.
        """
        import json as _json

        history = [
            entry
            for _ts, entries in s.chat_history.get(a.session, [])
            for entry in entries
        ][-8:]

        def events():
            try:
                for sentence in s.planner.converse_stream(
                    a.question, a.language or detect(a.question), history=history
                ):
                    yield "data: " + _json.dumps({"sentence": sentence}) + "\n\n"
            except Problem as exc:
                yield "data: " + _json.dumps({"error": str(exc)}) + "\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    @app.post("/api/report")
    def report(a: Ask):
        try:
            return s.ask(a)
        except Problem as exc:
            if a.question:
                return (
                    message(str(exc), "en")
                    if not str(exc).startswith("Selection is stale")
                    else fail(str(exc))
                )
            raise

    @app.post("/api/clear")
    def clear():
        with s.lock:
            s.context.clear()
            s.dialogue.sessions.clear()
        return {"ok": True}

    @app.post("/api/cache/clear")
    def clear_cache():
        # Explicit user action only; report history and Google credentials remain separate.
        s.cache.clear()
        return {"ok": True, "cache": s.cache.stats()}

    @app.post("/api/listen")
    async def listen(req: Request, language: str = ""):
        from starlette.concurrency import run_in_threadpool

        if language and language not in WORDS:
            raise Problem("Unsupported language hint.")
        return await run_in_threadpool(s.stt.transcribe, await req.body(), language)

    @app.websocket("/api/voice")
    async def voice(ws: WebSocket):
        await s.voice.handle(ws, s)

    @app.post("/api/speak")
    def speak(a: Say):
        return Response(s.tts.speak(a.text, a.language), media_type="audio/wav")

    dist = ROOT / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app


def main():
    if not (ROOT / "frontend" / "dist" / "index.html").exists():
        raise SystemExit("Run Build.cmd first.")
    s = Service(settings())
    server = uvicorn.Server(
        uvicorn.Config(
            create(s),
            host="127.0.0.1",
            port=8765,
            access_log=False,
            ws="websockets-sansio",
            ws_max_size=65536,
            proxy_headers=False,
            log_level="warning",
        )
    )

    def launch():
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.1)
        while True:
            with s.lock:
                s.launch = secrets.token_urlsafe(32)
                link = ORIGIN + "/#" + s.launch
            if not webbrowser.open(link):
                print("Private one-time local link", link)
            try:
                input(
                    "Voice Agent running. Enter reopens the UI. Ctrl+C stops the server.\n"
                )
            except EOFError:
                return

    threading.Thread(target=launch, daemon=True).start()
    try:
        server.run()
    finally:
        s.prefetch.close()


if __name__ == "__main__":
    main()
