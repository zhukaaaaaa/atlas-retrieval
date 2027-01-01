"""Run a bounded, local-only HTTP benchmark against Atlas."""
import argparse
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from urllib.request import urlopen

QUERIES = ('Almaty', 'Алматы', 'Tokyo', 'Токио', 'London', 'Лондон')


def run(port, workers, count, mode):
    def request(i):
        query = urlencode(dict(q=QUERIES[i % len(QUERIES)], mode=mode, k=5))
        start = time.perf_counter()
        try:
            with urlopen(f'http://127.0.0.1:{port}/search?{query}', timeout=15) as response:
                if not json.load(response)['results']:
                    return None
        except (OSError, ValueError, KeyError):
            return None
        return (time.perf_counter() - start) * 1000

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(request, range(len(QUERIES))))
        start = time.perf_counter()
        samples = sorted(v for v in pool.map(request, range(count)) if v is not None)
        elapsed = time.perf_counter() - start

    def percentile(p):
        return round(samples[math.ceil(len(samples)*p)-1], 2) if samples else None

    return dict(mode=mode, requests=count, workers=workers, failed=count-len(samples),
                successful_rps=round(len(samples)/elapsed, 2), p50_ms=percentile(.5),
                p95_ms=percentile(.95), p99_ms=percentile(.99))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--workers', type=int, choices=range(1, 17), default=4)
    parser.add_argument('--count', type=int, default=300)
    parser.add_argument('--mode', choices=['bm25', 'dense', 'hybrid', 'rerank', 'adaptive'], default='hybrid')
    args = parser.parse_args()
    if not 1 <= args.count <= 10000:
        parser.error('count must be between 1 and 10000')
    result = run(**vars(args))
    print(json.dumps(result))
    raise SystemExit(int(result['failed'] > 0))
