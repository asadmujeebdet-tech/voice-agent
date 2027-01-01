import re
from .spec import QuerySpec
from ..core import Problem


def validate_query(spec: QuerySpec, catalog):
    if spec.source not in ("ga4", "realtime", "ads", "admob"):
        raise Problem("Unsupported reporting source.")
    if not re.fullmatch(r"[\w.-]{1,100}", spec.resource):
        raise Problem("Invalid reporting resource.")
    fields = catalog.fields(spec.source, spec.resource)
    by_name = {field["api_name"]: field for field in fields}
    for name in spec.metrics:
        field = by_name.get(name)
        if not field or field["kind"] != "metric":
            raise Problem(f"Unknown or non-metric field: {name}")
    for name in spec.dimensions:
        field = by_name.get(name)
        if not field or field["kind"] != "dimension":
            raise Problem(f"Unknown or non-dimension field: {name}")
    for item in spec.filters:
        if item.field not in by_name:
            raise Problem(f"Unknown filter field: {item.field}")
    for item in spec.order:
        if item.field not in by_name:
            raise Problem(f"Unknown ordering field: {item.field}")
    return spec

