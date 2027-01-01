import re
from ..core import Problem


def gaql_escape(value):
    text = str(value)
    if "\n" in text or "\r" in text:
        raise Problem("Invalid GAQL literal.")
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


class AdsAdapter:
    def __init__(self, google):
        self.google = google

    def compile(self, spec):
        if not spec.metrics:
            raise Problem("Ads query requires at least one metric.")
        field = re.compile(r"^[a-z][a-z0-9_.]*$")
        names = spec.metrics + spec.dimensions
        names += [item.field for item in spec.filters]
        names += [item.field for item in spec.order]
        if any(not field.fullmatch(name) for name in names):
            raise Problem("Invalid Ads field name.")
        parts = ["SELECT", ", ".join(dict.fromkeys(names))]
        if spec.view:
            parts.append("FROM " + spec.view)
        clauses = []
        for item in spec.filters:
            if item.op == "eq":
                clauses.append(f"{item.field} = {gaql_escape(item.value)}")
            elif item.op == "in" and isinstance(item.value, list):
                clauses.append(
                    f"{item.field} IN ({', '.join(gaql_escape(v) for v in item.value)})"
                )
        if clauses:
            parts.append("WHERE " + " AND ".join(clauses))
        if spec.order:
            parts.append(
                "ORDER BY "
                + ", ".join(f"{item.field} {'ASC' if item.direction == 'asc' else 'DESC'}" for item in spec.order)
            )
        parts.append(f"LIMIT {spec.limit}")
        return " ".join(parts)

    def execute(self, owner, spec, manager=""):
        return self.google.search(owner, spec.resource, self.compile(spec), manager)
