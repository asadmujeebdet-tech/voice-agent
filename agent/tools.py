"""Typed tool registry: one tool per source, strict schemas.

The model may only *choose* a tool and fill its slots. It cannot
write GAQL/SQL, build URLs, name an unlisted metric/dimension, or
produce figures. Every tool call is validated into a Plan here, then
executed by deterministic Python readers through the LangGraph
report graph. Adding a capability means adding a tool or extending
an allowlist in code — never loosening a prompt.
"""

from .core import GROUPS, METRICS, Plan, Problem

TOOLS = {
    "ga4_report": {
        "source": "ga4",
        "description": "GA4 metric report, optionally broken down by app, campaign, event, screen or app version, with one allowlisted dimension filter.",
        "metrics": METRICS["ga4"],
        "groups": sorted(GROUPS["ga4"]),
        "actions": ["summary", "rank", "trend", "anomaly"],
    },
    "ga4_funnel": {
        "source": "ga4",
        "description": "Ordered GA4 event/screen drop-off funnel with unique users per step.",
        "metrics": ["users", "total_users", "events"],
        "groups": ["event", "screen"],
        "actions": ["funnel"],
    },
    "ga4_realtime": {
        "source": "ga4",
        "description": "GA4 realtime snapshot (last 30 minutes).",
        "metrics": METRICS["realtime"],
        "groups": ["total"],
        "actions": ["summary"],
    },
    "admob_report": {
        "source": "admob",
        "description": "AdMob earnings/activity report by app or mediation.",
        "metrics": METRICS["admob"],
        "groups": sorted(GROUPS["admob"]),
        "actions": ["summary", "rank", "trend", "anomaly"],
    },
    "ads_report": {
        "source": "ads",
        "description": "Google Ads spend/performance report by campaign or app.",
        "metrics": METRICS["ads"],
        "groups": sorted(GROUPS["ads"]),
        "actions": ["summary", "rank", "trend", "anomaly"],
    },
    "clarify": {
        "source": "",
        "description": "Ask one counter-question with choices. Use when account, metric or period is ambiguous.",
        "metrics": [],
        "groups": [],
        "actions": [],
    },
    "converse": {
        "source": "",
        "description": "General explanation/conversation. No account data, no figures about the user's accounts.",
        "metrics": [],
        "groups": [],
        "actions": [],
    },
}

_PLAN_TOOL = {
    "ga4_report": "ga4",
    "ga4_funnel": "ga4",
    "ga4_realtime": "realtime",
    "admob_report": "admob",
    "ads_report": "ads",
    "clarify": "clarify",
}


def tool_catalog():
    """Compact catalog safe to show the model (no credentials/IDs)."""
    return {
        name: {
            "description": spec["description"],
            "metrics": list(spec["metrics"]),
            "groups": list(spec["groups"]),
            "actions": list(spec["actions"]),
        }
        for name, spec in TOOLS.items()
    }


def validate_tool_call(name, args):
    """Validate a model-proposed tool call into a Plan, or fail closed."""
    if name not in TOOLS:
        raise Problem(f"Unknown tool: {name}. Choose a supported report tool.")
    if name == "converse":
        raise Problem("Conversation is handled outside reporting tools.")
    spec = TOOLS[name]
    data = dict(args or {})
    data["tool"] = _PLAN_TOOL[name]
    if name == "ga4_funnel":
        data["action"] = "funnel"
    if spec["metrics"] and data.get("metric") not in spec["metrics"]:
        raise Problem(
            f"{name} does not support metric {data.get('metric')!r}. "
            f"Allowed: {', '.join(spec['metrics'])}."
        )
    if spec["groups"] and data.get("group", "total") not in spec["groups"]:
        raise Problem(
            f"{name} does not support group {data.get('group')!r}. "
            f"Allowed: {', '.join(spec['groups'])}."
        )
    if spec["actions"] and data.get("action", "summary") not in spec["actions"]:
        raise Problem(
            f"{name} does not support action {data.get('action')!r}. "
            f"Allowed: {', '.join(spec['actions'])}."
        )
    try:
        return Plan.model_validate(data)
    except ValueError as exc:
        raise Problem(f"Invalid {name} call: {exc}") from None


def tool_for_plan(plan):
    """Reverse mapping used by the LangGraph router."""
    if plan.tool == "clarify":
        return "clarify"
    if plan.tool == "realtime":
        return "ga4_realtime"
    if plan.tool == "ga4" and plan.action == "funnel":
        return "ga4_funnel"
    return {"ga4": "ga4_report", "admob": "admob_report", "ads": "ads_report"}[
        plan.tool
    ]
