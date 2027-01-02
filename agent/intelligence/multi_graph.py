"""Bounded LangGraph for authorized multi-source analytics requests.

Only pre-authorized Resource objects and the existing registered read-only
reporting readers enter this graph. The LLM never receives credentials or clients.
"""
from typing import TypedDict

from langgraph.graph import END, StateGraph

from ..cache import ReportCache
from ..core import Problem, Resource
from ..planner import Registry
from ..portfolio import _run_portfolio_resource, report_portfolio
from .evidence import Evidence, build_evidence
from .request import AnalyticsRequest
from .response import compose_response


class AnalyticsState(TypedDict):
    request: AnalyticsRequest
    resources: dict[str, list[Resource]]
    registry: Registry
    cache: ReportCache | None
    ttl: int
    results: list[dict]
    evidence: list[Evidence]
    response: dict


def _source(plan):
    return "ga4" if plan.tool == "realtime" else plan.tool


class AnalyticsGraph:
    """Execute at most four validated tasks over caller-authorized resources."""

    def __init__(self):
        graph = StateGraph(AnalyticsState)
        graph.add_node("authorize", self._authorize)
        graph.add_node("execute", self._execute)
        graph.add_node("verify", self._verify)
        graph.add_node("compose", self._compose)
        graph.set_entry_point("authorize")
        graph.add_edge("authorize", "execute")
        graph.add_edge("execute", "verify")
        graph.add_edge("verify", "compose")
        graph.add_edge("compose", END)
        self.graph = graph.compile()

    @staticmethod
    def _authorize(state):
        request = state["request"]
        resources = state["resources"]
        if not 2 <= len(request.tasks) <= 4:
            raise Problem("Multi-source requests must contain two to four reporting tasks.")
        for task in request.tasks:
            plan = task.plan
            source = _source(plan)
            if source not in ("ga4", "ads", "admob") or plan.tool == "realtime":
                raise Problem("Unsupported source in a multi-task historical report.")
            allowed = resources.get(source, [])
            if not allowed:
                raise Problem(f"No authorized {source} reporting account was selected.")
            if any(resource.source != source for resource in allowed):
                raise Problem("A reporting task was paired with an incompatible account.")
            if len(allowed) > 30:
                raise Problem("Too many accounts selected for one analytics task.")
        return {}

    @staticmethod
    def _execute(state):
        results = []
        for task in state["request"].tasks:
            plan = task.plan
            source = _source(plan)
            resources = state["resources"][source]
            task_ttl = (
                min(state["ttl"], 60)
                if plan.period in ("today", "this_week", "this_month")
                else state["ttl"]
            )
            if len(resources) == 1:
                result = _run_portfolio_resource(
                    state["registry"], plan, resources[0], state["cache"], task_ttl
                )
            else:
                # Existing portfolio logic deduplicates shared IDs and keeps currencies
                # separate. It also marks partial coverage instead of hiding failures.
                result = report_portfolio(
                    state["registry"], plan, resources,
                    cache=state["cache"], cache_ttl=task_ttl
                )
            if not isinstance(result, dict):
                raise Problem("A reporting tool returned an invalid result.")
            results.append(result)
        return {"results": results}

    @staticmethod
    def _verify(state):
        evidence = []
        for task, result in zip(state["request"].tasks, state["results"]):
            source = _source(task.plan)
            evidence.append(
                build_evidence(task.plan, state["resources"][source], result)
            )
        if len(evidence) != len(state["request"].tasks):
            raise Problem("Not every requested metric has verified evidence.")
        return {"evidence": evidence}

    @staticmethod
    def _compose(state):
        response = compose_response(
            state["request"], state["results"], state["evidence"]
        )
        return {"response": response}

    def run(self, request, resources, registry, cache=None, ttl=1800):
        state: AnalyticsState = {
            "request": request,
            "resources": resources,
            "registry": registry,
            "cache": cache,
            "ttl": ttl,
            "results": [],
            "evidence": [],
            "response": {},
        }
        result = self.graph.invoke(state)
        response = result.get("response")
        if not isinstance(response, dict) or not response.get("answer"):
            raise Problem("The analytics workflow did not produce a verified answer.")
        return response
