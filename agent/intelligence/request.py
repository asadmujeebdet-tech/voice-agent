"""Strict, bounded request contract for multi-step analytics questions."""
from typing import Literal

from pydantic import Field, model_validator

from ..core import Plan, Strict


class AnalyticsTask(Strict):
    plan: Plan

    @model_validator(mode="after")
    def reportable(self):
        if self.plan.tool == "clarify":
            raise ValueError("A multi-task request cannot contain a clarification plan.")
        return self


class AnalyticsRequest(Strict):
    intent: Literal[
        "cross_source_analysis",
        "multi_metric_analysis",
        "comparison",
        "trend",
        "ranking",
        "diagnosis",
    ]
    language: str = Field(default="en", pattern=r"^[a-z]{2,3}$")
    tasks: list[AnalyticsTask] = Field(min_length=2, max_length=4)
    analysis: list[
        Literal["summarize", "compare", "trend", "rank", "cost_change", "diagnose"]
    ] = Field(default_factory=lambda: ["summarize"], max_length=6)
    entities: dict[Literal["app", "campaign", "account"], str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def consistent_tasks(self):
        keys = []
        periods = set()
        for task in self.tasks:
            plan = task.plan
            source = "ga4" if plan.tool == "realtime" else plan.tool
            key = (source, plan.metric, plan.group, plan.match)
            if key in keys:
                raise ValueError("Duplicate analytics task.")
            keys.append(key)
            periods.add((plan.period, plan.days, plan.start, plan.end))
        if len(periods) != 1:
            raise ValueError("All tasks in one request must use the same reporting window.")
        if len({("ga4" if x.plan.tool == "realtime" else x.plan.tool) for x in self.tasks}) > 1:
            if any(x.plan.tool == "realtime" for x in self.tasks):
                raise ValueError("Realtime cannot be mixed with historical reports.")
        return self

    def plans(self):
        return [task.plan for task in self.tasks]
