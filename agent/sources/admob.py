from ..core import Problem


class AdMobAdapter:
    NETWORK_COMPATIBLE = {
        "DATE", "WEEK", "MONTH", "APP", "AD_UNIT", "AD_TYPE", "FORMAT",
        "COUNTRY", "PLATFORM", "OS_VERSION", "SDK_VERSION", "APP_VERSION",
        "SERVING_RESTRICTION",
    }

    def execute(self, google, owner, spec, report="network"):
        if report not in ("network", "mediation"):
            raise Problem("Unknown AdMob report.")
        method = "mediationReport:generate" if report == "mediation" else "networkReport:generate"
        url = f"https://admob.googleapis.com/v1/accounts/{spec.resource}/{method}"
        if spec.date.preset not in ("today", "yesterday", "last_7_days", "last_28_days", "last_30_days", "custom"):
            raise Problem("Unsupported AdMob date preset.")
        return google.request(owner, "admob", url, body={"reportSpec": spec.model_dump(exclude_none=True)})
