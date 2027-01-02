"""LangGraph orchestration for validated, read-only Google reporting tools.

The LLM never receives connector credentials or an HTTP client. It returns the
existing constrained Plan; this graph routes that validated plan to exactly one
registered Python reporting reader.
"""

from typing import TypedDict

from langgraph.graph import END, StateGraph

from ..core import Plan, Problem, Resource
from ..planner import Registry
from ..cache import ReportCache
from ..portfolio import _run_portfolio_resource
from ..tools import tool_for_plan


class ReportState(TypedDict):
    plan: Plan
    resource: Resource
    registry: Registry
    cache: ReportCache | None
    ttl: int
    identity: str
    result: dict


def _source_for(plan: Plan) -> str:
    return "ga4" if plan.tool == "realtime" else plan.tool


def _execute_tool(expected_source: str):
    """Build a source-specific graph node backed by the existing safe reader."""

    def execute(state: ReportState) -> dict:
        plan = state["plan"]
        resource = state["resource"]
        if _source_for(plan) != expected_source or resource.source != expected_source:
            raise Problem("Reporting tool and authorized account do not match.")
        result = _run_portfolio_resource(
            state["registry"],
            plan,
            resource,
            None if plan.tool == "realtime" else state["cache"],
            state["ttl"],
        )
        result["identity"] = state["identity"]
        result["tool"] = tool_for_plan(plan)
        return {"result": result}

    return execute


def _route(state: ReportState) -> str:
    # Route by typed tool name (agent/tools.py), not just by source,
    # so ga4_funnel is a distinct node from ga4_report.
    tool = tool_for_plan(state["plan"])
    if tool not in ("ga4_report", "ga4_funnel", "ga4_realtime", "ads_report", "admob_report"):
        raise Problem("Unsupported reporting tool.")
    return tool


class ReportGraph:
    """A bounded, deterministic graph over the app's registered read-only tools."""

    def __init__(self):
        graph = StateGraph(ReportState)
        graph.add_node("route", lambda state: {})
        graph.add_node("ga4_report", _execute_tool("ga4"))
        graph.add_node("ga4_funnel", _execute_tool("ga4"))
        graph.add_node("ga4_realtime", _execute_tool("ga4"))
        graph.add_node("ads_report", _execute_tool("ads"))
        graph.add_node("admob_report", _execute_tool("admob"))
        graph.set_entry_point("route")
        graph.add_conditional_edges(
            "route",
            _route,
            {
                "ga4_report": "ga4_report",
                "ga4_funnel": "ga4_funnel",
                "ga4_realtime": "ga4_realtime",
                "ads_report": "ads_report",
                "admob_report": "admob_report",
            },
        )
        for node in ("ga4_report", "ga4_funnel", "ga4_realtime", "ads_report", "admob_report"):
            graph.add_edge(node, END)
        self.graph = graph.compile()

    def run(
        self,
        plan: Plan,
        resource: Resource,
        registry: Registry,
        cache: ReportCache | None,
        ttl: int,
        identity: str = "",
    ) -> dict:
        """Execute one already-authorized resource; never resolves account names."""
        expected = _source_for(plan)
        if expected != resource.source:
            raise Problem("Reporting tool and authorized account do not match.")
        state: ReportState = {
            "plan": plan,
            "resource": resource,
            "registry": registry,
            "cache": cache,
            "ttl": ttl,
            "identity": identity,
            "result": {},
        }
        result = self.graph.invoke(state).get("result")
        if not isinstance(result, dict):
            raise Problem("The reporting tool returned no verifiable result.")
        return result
