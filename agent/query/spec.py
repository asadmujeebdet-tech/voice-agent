from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DateSpec(StrictModel):
    preset: Literal[
        "today", "yesterday", "last_7_days", "last_28_days", "last_30_days",
        "this_week", "last_week", "this_month", "last_month", "custom"
    ] = "last_7_days"
    start: str = ""
    end: str = ""


class FilterSpec(StrictModel):
    field: str = Field(min_length=1, max_length=300)
    op: Literal["eq", "ne", "contains", "not_contains", "gt", "gte", "lt", "lte", "in"] = "eq"
    value: str | int | float | list[str | int | float]


class OrderSpec(StrictModel):
    field: str
    direction: Literal["asc", "desc"] = "desc"


class CompareSpec(StrictModel):
    preset: Literal["none", "previous_period", "previous_week", "previous_month", "custom"] = "none"
    start: str = ""
    end: str = ""


class QuerySpec(StrictModel):
    source: Literal["ga4", "realtime", "ads", "admob"]
    resource: str = Field(min_length=1, max_length=100)
    view: str = Field(default="total", min_length=1, max_length=100)
    metrics: list[str] = Field(min_length=1, max_length=10)
    dimensions: list[str] = Field(default_factory=list, max_length=9)
    filters: list[FilterSpec] = Field(default_factory=list, max_length=50)
    date: DateSpec = Field(default_factory=DateSpec)
    compare: CompareSpec = Field(default_factory=CompareSpec)
    order: list[OrderSpec] = Field(default_factory=list, max_length=10)
    limit: int = Field(default=10, ge=1, le=100)

    @model_validator(mode="after")
    def unique_fields(self):
        if len(set(self.metrics)) != len(self.metrics):
            raise ValueError("Metric names must be unique")
        if len(set(self.dimensions)) != len(self.dimensions):
            raise ValueError("Dimension names must be unique")
        if self.source == "realtime" and self.date.preset != "today":
            raise ValueError("Realtime uses a current snapshot")
        return self

