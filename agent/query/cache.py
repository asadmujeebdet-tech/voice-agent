from ..cache import ReportCache


class QueryCache(ReportCache):
    def key(self, spec):
        import json
        return json.dumps(spec.model_dump(), sort_keys=True, ensure_ascii=False)

