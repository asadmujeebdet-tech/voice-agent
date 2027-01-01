from ..core import Problem


class GA4Adapter:
    def __init__(self, google):
        self.google = google

    def execute(self, owner, spec):
        if len(spec.metrics) > 10 or len(spec.dimensions) > 9:
            raise Problem("GA4 accepts up to 10 metrics and 9 dimensions.")
        url = f"https://analyticsdata.googleapis.com/v1beta/properties/{spec.resource}:runReport"
        body = {
            "metrics": [{"name": name} for name in spec.metrics],
            "dimensions": [{"name": name} for name in spec.dimensions],
            "metricAggregations": ["TOTAL"],
            "limit": str(spec.limit),
        }
        return self.google.request(owner, "ga4", url, body=body)
