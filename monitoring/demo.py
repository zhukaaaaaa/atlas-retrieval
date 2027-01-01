"""Send a short, fixed workload to local Atlas with the reranker enabled."""
from collections import Counter
from urllib.parse import urlencode
from urllib.request import urlopen
import json
import time

counts = Counter()
for i in range(12):
    for mode in ("bm25", "dense", "hybrid", "adaptive", "rerank"):
        for q in ("Алматы Қазақстан", "Қостанай қаласы", "Sydney Australia"):
            params = urlencode(dict(mode=mode, q=q))
            with urlopen("http://127.0.0.1:8765/search?" + params, timeout=30) as r:
                if not json.load(r)["results"]:
                    raise RuntimeError("Empty search response")
                counts[mode] += 1
    time.sleep(1)
print(dict(counts))
