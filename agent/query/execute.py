from ..core import Problem
from ..sources.ga4 import GA4Adapter
from ..sources.ads import AdsAdapter
from ..sources.admob import AdMobAdapter


class QueryExecutor:
    def __init__(self, google):
        self.google = google

    def execute(self, owner, spec, manager=""):
        if spec.source in ("ga4", "realtime"):
            if spec.source == "realtime":
                return self.google.request(
                    owner,
                    "ga4",
                    f"https://analyticsdata.googleapis.com/v1beta/properties/{spec.resource}:runRealtimeReport",
                    body={
                        "metrics": [{"name": name} for name in spec.metrics],
                        "dimensions": [{"name": name} for name in spec.dimensions],
                        "limit": str(spec.limit),
                    },
                )
            return GA4Adapter(self.google).execute(owner, spec)
        if spec.source == "ads":
            return AdsAdapter(self.google).execute(owner, spec, manager)
        if spec.source == "admob":
            return AdMobAdapter().execute(self.google, owner, spec)
        raise Problem("Unsupported query source.")
