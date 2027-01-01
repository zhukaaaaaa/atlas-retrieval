"""Per-server registry. Never use raw request parameters as labels."""
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

MODES = ("hybrid", "dense", "bm25", "rerank", "adaptive")


class SearchMetrics:
    def __init__(self):
        self.registry = CollectorRegistry()
        self.requests = Counter("atlas_search_requests", "Completed searches",
                                ["mode", "status"], registry=self.registry)
        self.duration = Histogram("atlas_search_duration_seconds",
                                  "Successful search HTTP latency", ["mode"],
                                  buckets=(.005, .01, .025, .05, .075, .1, .15, .2,
                                           .3, .5, .75, 1, 1.5, 2, 3, 5, 10, 30),
                                  registry=self.registry)
        self.active = Gauge("atlas_search_in_flight", "Current search requests",
                            registry=self.registry)
        self.adaptive = Counter("atlas_adaptive_decisions", "Successful adaptive searches",
                                ["decision"], registry=self.registry)
        self.batches = Counter("atlas_model_batches", "ONNX batches by request count",
                               ["size"], registry=self.registry)
        self.cache = Counter("atlas_cache", "Cache lookup outcome", ["state"], registry=self.registry)
        for decision in ("rerank", "retain", "fallback", "cached"):
            self.adaptive.labels(decision)
        for mode in MODES:
            self.duration.labels(mode)
            for status in ("2xx", "4xx", "5xx"):
                self.requests.labels(mode, status)

    def observe(self, mode, status, seconds, result):
        mode = mode if mode in MODES else "invalid"
        self.requests.labels(mode, f"{status // 100}xx").inc()
        if status == 200:
            self.cache.labels(result.get("cache", "off")).inc()
            self.duration.labels(mode).observe(seconds)
            if mode == "adaptive":
                used = any("logit" in r for r in result["results"])
                self.adaptive.labels("cached" if result.get("cache") == "hit" else
                                     "fallback" if result.get("fallback") else
                                     "rerank" if used else "retain").inc()
