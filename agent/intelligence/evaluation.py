"""Small deterministic evaluation helpers for semantic and planner regression sets."""


def request_pairs(request):
    return {
        ("ga4" if item.plan.tool == "realtime" else item.plan.tool, item.plan.metric)
        for item in request.tasks
    }


def score_pairs(actual, expected):
    actual, expected = set(actual), set(expected)
    true_positive = len(actual & expected)
    precision = true_positive / len(actual) if actual else 0.0
    recall = true_positive / len(expected) if expected else 1.0
    exact = actual == expected
    return {
        "exact_match": exact,
        "precision": precision,
        "recall": recall,
        "false_positives": sorted(actual - expected),
        "missed": sorted(expected - actual),
    }
