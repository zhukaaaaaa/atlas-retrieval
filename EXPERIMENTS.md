# Atlas · Reproduction guide

[Project overview](README.md)

## Reproduce the demo

Python 3.13 with SQLite FTS5. Run from this directory in a virtual environment.

    python -m pip install -r requirements.txt
    python model.py
    python build.py
    python dense.py
    python -m unittest
    python evaluate.py
    python app.py

To include a small Python documentation sample, optionally run `python crawl.py https://docs.python.org/3/ 4` before build.py. Only crawl a trusted origin.

Open http://127.0.0.1:8765/ or call GET /search?q=Almaty&mode=hybrid&k=5 and GET /contents/140519 using an ID returned by search. Modes: bm25, dense, hybrid. k ranges from 1 to 50. IDs are local to each build. Stop the server before rebuilding and always regenerate vectors after build.py.

## Design

- GeoNames via geonamescache, population threshold 500. Babel supplies translated country names. Alternate place names support different scripts. Population and capital labels reflect the dataset snapshot and can be stale.
- Optional bounded breadth-first HTML crawl. Trusted single origin, no redirects, robots.txt checks, minimum one second between requests, exact text deduplication. Each successful run replaces the previous page sample. Live pages can change.
- SQLite FTS5 BM25 searches titles, descriptions and aliases (weights 6/1/2). Query tokens use OR, without morphological analysis.
- Quantized multilingual MiniLM on CPU. Mean pooling, L2 normalization and exhaustive cosine similarity over the 5,000 most populous city records plus crawled pages. Text is truncated to 64 tokens. Run python dense.py 250000 to expand coverage at higher compute and memory cost.
- Hybrid uses reciprocal rank fusion over two top-60 lists with constant 12. Dense-only matches for unrelated queries can be weak. No relevance cutoff.

## Serving and overload behavior

FastAPI serves the existing endpoints on Uvicorn. The default mode remains
Hybrid. The optional cross-encoder worker waits up to 6 ms for a second
job and runs at most 32 pairs per batch. Each request receives its own
slice of the scores. Four jobs can wait. A queued request can wait 120 ms
for admission. Inference already underway runs to completion.

If the queue fills or the admission deadline expires, Adaptive returns
the existing Hybrid ordering with `fallback="hybrid"`. Explicit reranking
still returns 503 when busy. Fallback responses are never cached.

Optional Redis on loopback uses a 120-second TTL, a fresh namespace on
startup and a hash of query, mode and result count. Only successful
responses are stored. A timeout or connection failure bypasses the cache.
The API reports hit, miss, off or unavailable in `cache`.

## Local search dashboard

On Windows x64 use PowerShell 7 from this directory. Build the index and
install the Python requirements above first. The launcher starts three
background processes on loopback. No Windows service or cloud resource is
created. Local users have read-only Grafana access without a password.

    python rerank_model.py
    pwsh -File monitoring/install.ps1
    pwsh -File monitoring/start.ps1 -Rerank

For a cached run add `-Cache` to both PowerShell commands after stopping
the previous stack. This installs a checksum-pinned community Redis build
for Windows and runs it on loopback port 16379 with a 64 MB limit, no disk
persistence and commands limited to the local demo. Other local clients
can access this unauthenticated instance. Use only on a trusted machine.
To use an existing local Redis set ATLAS_REDIS_PORT before running app.py.

Wait for [Atlas readiness](http://127.0.0.1:8765/ready) and
[Grafana](http://127.0.0.1:3000/d/atlas-search). Run
`python monitoring/demo.py` for 180 local searches across all five modes.
Use `pwsh -File monitoring/stop.ps1` to stop this instance. For a smaller
setup omit -Rerank and exercise only Hybrid, BM25 and MiniLM.

The [dashboard](monitoring/dashboards/search.json) shows total searches and
server errors since restart, adaptive model usage, scrape health, and
one-minute rates by mode, HTTP class and adaptive decision. The p95 chart
estimates successful HTTP latency from histogram buckets. Empty windows
have no latency value. Prometheus scrapes every five seconds and keeps one
day of local history. Dashboard time defaults to the last 15 minutes.

The optional exporter binds 127.0.0.1 on ATLAS_METRICS_PORT (9876 in the
launcher). The public search handler does not serve /metrics. Labels use
fixed mode and status categories. Archives, logs, binaries and databases
stay in the ignored data/monitor directory.

## Local load test

| Stage at 16 VUs | Successful RPS | p95 ms | Failed / requests | Hybrid fallbacks |
|---|---:|---:|---:|---:|
| Original Hybrid | 34.95 | 395 | 8 / 712 | — |
| FastAPI Hybrid | 33.96 | 415 | 0 / 687 | — |
| FastAPI Adaptive | 24.83 | 658 | 0 / 506 | 161 |
| Redis Hybrid | 61.14 | 19 | 0 / 1,221 | — |
| Redis Adaptive | 60.79 | 24 | 0 / 1,213 | 8 |

The [original run](monitoring/load_results.svg) stopped Adaptive after 8
VUs. The [uncached run](monitoring/direct_results.svg) served 2,377 searches
without client errors. At 16 VUs, only 8 of 169 Adaptive requests selected
for the model actually used it. The other 161 received Hybrid results.
The [Redis run](monitoring/redis_results.svg) had 4,364 hits out of 4,411
requests. This workload measures repeated lookups. It cannot predict the
hit rate for new traffic. Successful transport does not measure relevance.
The two new runs share the same serving changes and do not isolate the
individual effects of Uvicorn, fallback and batching.

With the local dashboard stack running and reranking enabled, run these
commands from the repository root. The installer also supplies k6 on Windows.

    python monitoring/load_test.py
    python monitoring/load_report.py

Run the test once per configuration. The reporter reads completed runs
from data/monitor and writes [uncached JSON](monitoring/direct_results.json)
and [Redis JSON](monitoring/redis_results.json) plus SVGs. Original reports
are preserved. The cache starts empty in a new process and persists across
the stages of a run.

The [k6 workload](monitoring/load.js) targets only loopback. It rotates six
queries with a 250 ms pause after each response. Hybrid and Adaptive run
separately, in that order, with 1, 4, 8 and 16 virtual users (VUs). Each
stage admits new iterations for 20 seconds and allows outstanding requests
to finish. A mode stops escalating at 25% failures. The two initial
readiness searches are excluded. This closed workload slows down as
latency rises. VUs represent active clients, not simultaneous in-flight
requests or a production capacity estimate.

The [original stage report](monitoring/load_results.json) counts malformed and empty
responses, HTTP failures and transport failures. The busy category requires
both HTTP 503 and the reranker admission error. Percentiles use nearest
rank over successful client wall times, including connection setup.
Success RPS divides valid responses by the interval from the first request
start through the last completion. The local acceptance target is p95 below
1,000 ms with fewer than 1% failures. Raw k6 events stay in data/monitor.
Use start_ms and end_ms as Grafana time bounds to inspect the run during
local retention. Prometheus estimates percentiles in one-minute windows
from server-side buckets, so those values differ from k6 client timings.

## Unseen cities (local)

[72 fixed queries](city_holdout.tsv) cover 24 cities in English, Russian and
Kazakh. Targets are disjoint from the earlier Kazakhstan and capital sets.
The queries include aliases, abbreviations and historical names. These are
handwritten examples with one expected GeoNames ID each. The three language
groups vary in wording and difficulty. No user logs were used.

After preparing the standard index, run the two experiments separately.

    python embedding_models.py
    python evaluate_embeddings.py
    python rerank_model.py
    python city_eval.py

**Dense retrieval.** Each quantized CPU encoder sees the same 512 most
populous cities, including all 24 targets. Input is the English title plus
the first clause of the description. Each query searches all 512 normalized
vectors by cosine similarity. MiniLM and [multilingual E5 small](https://huggingface.co/intfloat/multilingual-e5-small)
use masked mean pooling. E5 uses query and passage prefixes.
[BGE-M3](https://huggingface.co/BAAI/bge-m3) uses the first token for dense
retrieval only. Each model uses two threads, batches of 16 documents and
single queries after warmup. Timings exclude model loading and indexing.
The [report](embedding_results.json) includes index build time, vector bytes,
corpus fingerprint and individual results. This is a small closed candidate
pool. Scores do not estimate performance across all cities.

| Encoder | First / 72 | Top 10 / 72 | Kazakh top 10 / 24 | nDCG@10 | Median ms |
|---|---:|---:|---:|---:|---:|
| MiniLM | 45 | 60 | 17 | .7258 | 13.02 |
| E5 small | 51 | 69 | 22 | .8323 | 15.25 |
| BGE-M3 | 61 | 71 | 24 | .9208 | 97.44 |

BGE-M3 missed only the historical name Ленинград in the top ten. E5 small
is a candidate for a larger trial given its 384-dimensional vectors and
query cost. Switching encoders requires rebuilding the document vectors,
even when dimensions match. The serving model is unchanged.

**Full Atlas pipeline.** [Hybrid vs Adaptive](adaptive_holdout.json) uses the
existing MiniLM vectors and full lexical index. Calls alternate order. Each
query runs once per mode, so local timings are indicative.

| Mode | First / 72 | Top 10 / 72 | nDCG@10 | Median ms |
|---|---:|---:|---:|---:|
| Hybrid | 46 | 65 | .7900 | 79 |
| Adaptive | 55 | 64 | .8338 | 220 |

Adaptive invoked the cross-encoder 29 times. It promoted nine targets to
first place while dropping Saigon Vietnam from second out of the top ten.
Hybrid remains the default to limit latency.

## Optional second stage (local)

After building the index, install the [multilingual mMARCO cross-encoder](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1)
with the commands below. The installer verifies both files against pinned SHA-256
digests. Inference uses the local quantized ONNX model on CPU.

    python rerank_model.py
    python evaluate_rerank.py

In PowerShell run `$env:ATLAS_RERANK="1"; python app.py`. On Linux run
`ATLAS_RERANK=1 python app.py`. Docker users can build with
`docker build --build-arg WITH_RERANK=1 -t atlas:rerank .`.
The default installation still serves Hybrid, BM25 and MiniLM alone.

Try `Қостанай қаласы` and `Орал Қазақстан` in the selector. The API accepts
`mode=rerank` or `mode=adaptive` when enabled. Requests for disabled modes
return HTTP 503. See the admission and fallback rules above.

- Rerank takes the first 16 Hybrid hits even for k=1. It scores each query
  paired with the title and leading description, truncated to 96 tokens.
  A structured capital stays first. Sorting is stable on ties. Hits after
  position 16 retain their original order. Scored hits expose the original
  hybrid rank and a raw relevance logit, which is not a probability.
- Adaptive skips that pass when a capital was resolved or all query tokens
  appear in the leading document's title, body or aliases. Token coverage
  can miss ambiguity. The model cannot recover documents outside the window.

[Experiment](evaluate_rerank.py) and [per-query results](rerank_results.json).
Each of 15 Kazakhstan cities has three manually written queries including
historical names. One GeoNames ID is relevant per query. The script warms
each mode once and alternates order on successive queries. Timings are
single in-process observations on a local CPU. The adaptive rule was designed
after inspecting this set, so its scores need independent validation.

| Mode | First / 45 | Top 10 / 45 | nDCG@10 | Median ms |
|---|---:|---:|---:|---:|
| Hybrid | 40 | 41 | .8963 | 30.81 |
| Rerank | 37 | 42 | .8732 | 624.96 |
| Adaptive | 42 | 42 | .9333 | 32.35 |

Adaptive invoked the model for 7 queries, all in Kazakh. On the Kazakh
subset the median rose from 30.76 to 251.22 ms. Atyrau moved from seventh
to first and Kostanay entered the top ten at first place. Always reranking
also demoted Oral from first to tenth for `Орал Қазақстан`. Hybrid remains
the default. The test has no concurrent load or independent user judgments.

## Capital retrieval experiment (local)

Try `Германия астанасы` in Hybrid. A `capital #1` label marks a structured match.
The AWS link above points to an earlier version.

For explicit questions about capitals, the hybrid ranker resolves a country
against localized Babel names, common aliases and a limited set of Kazakh and
Russian inflections. Unknown names of at least six characters allow one edit
when it identifies a single country. The resolver promotes a GeoNames record
from the full local index, even outside the vector subset. Ambiguous names
fall back to ordinary fusion. Country metadata and population break ties
between cities sharing a capital label. This heuristic can fail with stale
names or multiple capitals. BM25 and MiniLM remain unchanged.

Run from the project root after building the index.

    python evaluate.py --baseline
    python evaluate.py
    python evaluate_capitals.py
    python evaluate_capitals.py --holdout

The first two commands write baseline_run.json and updated_run.json for the
original smoke set. The other commands compare both variants against the same
index and record per-query ranks. Each query has one expected GeoNames ID.

The [development set](capital_cases.tsv) contains 50 countries with two
templates per language. Its columns are GeoNames ID, English name, Russian
genitive, Kazakh name and Kazakh genitive. Some aliases were tuned on this set.
The [holdout](capital_holdout.tsv) uses ten other countries and three explicit
queries per country (English, Russian, Kazakh). Both sets are synthetic.

| Holdout | First before → after | Top 10 before → after | nDCG@10 before → after |
|---|---:|---:|---:|
| English | 1 → 9 | 10 → 10 | .613 → .936 |
| Russian | 0 → 8 | 9 → 10 | .527 → .913 |
| Kazakh | 0 → 8 | 3 → 9 | .128 → .829 |
| All 30 | 1 → 25 | 22 → 29 | .423 → .893 |

See [holdout ranks](holdout_results.json) and [development ranks](capital_results.json).
The abbreviation in `БАӘ астанасы` was missed. Alternative word order and
longer questions also caused rank-one misses. These numbers describe only
capital questions. General search quality and real user satisfaction remain unmeasured.

## Original local experiment before capital lookup

234,908 city records and 3 Python documentation pages. 5,003 dense vectors. One warmup per mode then 18 sequential in-process queries. See results.json for individual ranks and times.

| Mode | Recall@10 | nDCG@10 | Median ms | p95 ms |
|---|---:|---:|---:|---:|
| BM25 | .333 | .333 | 8.25 | 68.82 |
| MiniLM | .722 | .694 | 4.57 | 7.50 |
| Hybrid | .833 | .662 | 9.22 | 53.78 |

Fusion returned the target in 15 of 18 top tens, but ranked some hits lower than MiniLM. The dataset contains six city targets with three language variants each and one relevant GeoNames ID per query. All targets are in the dense subset. This favors dense retrieval. The modes search different candidate pools. With only 18 measurements p95 is the maximum. These are smoke tests, not production estimates. Next experiment: compare identical candidate pools and add independently judged queries covering smaller towns and web pages.


## Sources

[GeoNames](https://www.geonames.org/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), reformatted with localized country names and aliases. [Python documentation](https://docs.python.org/3/) sampled at build time. [MiniLM ONNX weights](https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2). Generated data and weights are excluded from Git.

## Run the city-only container

    docker build -t atlas:local .
    docker run --rm -p 127.0.0.1:8765:8765 atlas:local

The build downloads the checksum-verified model assets and indexes GeoNames from scratch. Local data and crawled pages stay outside the image. The container uses the 5,000 most populous city records for dense retrieval. Its results can differ from the experiment above. Run the suite with `docker run --rm atlas:local python -m unittest -v`. GitHub Actions builds the image, runs these tests, starts the service and exercises its published port on pushes and pull requests.

## Historical HTTP benchmark

With Atlas running, use a second terminal.

    python benchmark.py --mode hybrid --workers 4 --count 300

One Windows CPU run on the original local index (234,911 documents and 5,003 vectors). Four concurrent clients repeated six city queries with k=5 over loopback. Each mode had six warmup requests. Latency includes HTTP and JSON decoding. Percentiles use nearest rank. Failed requests include timeouts, errors and empty result sets. This measures a small warm workload, not production capacity or search relevance.

| Mode | Successes | Requests/s | p50 ms | p95 ms | p99 ms |
|---|---:|---:|---:|---:|---:|
| Hybrid | 300/300 | 165.77 | 21.45 | 51.80 | 63.14 |
| BM25 | 300/300 | 195.33 | 18.31 | 46.92 | 60.17 |
| Dense | 300/300 | 216.80 | 14.33 | 34.93 | 40.50 |

## Operations

- GET /health returns process status. GET /ready checks that the database has a row and the vector index contains IDs. Use /ready for container health checks.
- One JSON event per GET reports the route category, status and server latency. Access events omit query strings and document IDs.
- Set ATLAS_EMF=1 to emit CloudWatch Embedded Metric Format to stdout. Forward these events via an ECS awslogs driver to collect Requests, Errors (5xx) and LatencyMs in the Atlas namespace by Service and Route. This option alone does not create resources or transmit logs.
- Keep the demo on loopback. For public workloads configure TLS, concurrency and rate limits at the reverse proxy.
