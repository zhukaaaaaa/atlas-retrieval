# Atlas · Multilingual search

Search 234,908 cities in Kazakh, Russian and English. Atlas shows how lexical matching, multilingual embeddings and a second ranking pass change the results for the same query.

[**Try the AWS demo**](https://13.127.46.229/) · [Run the experiments](EXPERIMENTS.md) · [Load test](monitoring/direct_results.svg) · [Release checks](RELEASE.md)

The [AWS build](https://github.com/zhukaaaaaa/atlas-retrieval/tree/1d07b9fcf2352902c52a68051a6cc406ad35a72d) includes the cross-encoder. Try [Almaty with reranking](https://13.127.46.229/search?q=Almaty&mode=rerank&k=1) or search for `столица Франции` in Hybrid mode. Redis and the monitoring stack run locally.

## One query, three rankings

The AWS and local results differ. In an HTTPS check with `k=10`, Hybrid missed Kostanay in the top ten for `Қостанай қаласы`. Rerank and Adaptive placed it second, behind Taza. The table below reports the local experiment.

`Қостанай қаласы` means “the city of Kostanay”. On the local index, the first two retrieval methods both miss Kostanay at rank one. The cross-encoder scores the query together with each candidate and recovers it.

| Local mode | First | Second | Third |
|---|---|---|---|
| BM25 | Taza | Dikirnis | Berbera |
| Hybrid | Taza | Tsentralnyi | Dikirnis |
| Adaptive | **Kostanay** | Taza | Tsentralnyi |

Always reranking has a downside. For `Орал Қазақстан` it moved Oral from first to tenth. Adaptive keeps the top match if all query tokens already appear in its title, description or aliases. [Compare all 45 development queries](rerank_results.json).

## Architecture

```mermaid
flowchart TD
    A[Browser or JSON client] --> B[FastAPI and Uvicorn]
    B --> C{Redis cache hit?}
    C -->|Yes| R[Ranked results]
    C -->|Miss or disabled| D[Choose retrieval mode]
    D --> F[SQLite FTS5 · 234,908 cities]
    D --> G[MiniLM · 5,000 cities]
    F --> H[Reciprocal rank fusion]
    G --> H
    H --> I[Resolve explicit capital questions]
    I -->|Hybrid or confident match| R
    I -->|Uncertain Adaptive match| J[Batch up to 2 requests · top 16 each]
    J -->|Admitted| K[ONNX cross-encoder]
    J -->|Queue full or deadline| R
    K --> R
    B -. metrics .-> P[Prometheus]
    P --> Q[Grafana]
```

The diagram follows the hybrid path. BM25 and MiniLM can also run independently. A structured capital match stays first. When Adaptive falls back, the API sets `fallback` to `hybrid` and skips the cache write.

## What changed on unseen cities?

[72 fixed queries](city_holdout.tsv) cover 24 cities absent from the development sets. Each query has one expected GeoNames ID. On the full lexical index with 5,003 dense vectors, Adaptive improved first-place hits from **46 to 55**. It also lost one top-ten hit and increased median latency.

| Pipeline | First / 72 | Top ten / 72 | nDCG@10 | Median |
|---|---:|---:|---:|---:|
| Hybrid | 46 | 65 | 0.790 | 79 ms |
| Adaptive | 55 | 64 | 0.834 | 220 ms |

A separate [dense-only comparison](embedding_results.json) used the same 512 cities for all encoders. BGE-M3 found 71 of 72 targets in the top ten at a median of 97 ms. E5 Small found 69 at 15 ms. The serving model remains MiniLM. [Methods and per-language results](EXPERIMENTS.md#unseen-cities-local).

## Run locally

Use Python 3.13 with SQLite FTS5 in a fresh virtual environment. Run from the repository root.

```sh
python -m pip install -r requirements.txt
python model.py
python build.py
python dense.py
python -m unittest
python app.py
```

Open [Atlas](http://127.0.0.1:8765/) or [request five results](http://127.0.0.1:8765/search?q=Almaty&mode=hybrid&k=5). To try Adaptive, stop the server, run `python rerank_model.py` and start it with `ATLAS_RERANK=1`. In PowerShell use `$env:ATLAS_RERANK="1"` before `python app.py`.

[Docker instructions](EXPERIMENTS.md#run-the-city-only-container) · [Windows monitoring stack](EXPERIMENTS.md#local-search-dashboard) · [Data and model credits](EXPERIMENTS.md#sources)

## Load and graceful degradation

At 16 virtual users the uncached Adaptive run returned 506 valid responses. It used the model 8 times and fell back under load 161 times. The remaining 337 requests kept the initial ranking. A successful HTTP response alone cannot measure search quality.

![Local k6 results without Redis, including fallback counts](monitoring/direct_results.svg)

The [Redis run](monitoring/redis_results.svg) repeated six queries with a 250 ms pause. It served 4,364 of 4,411 requests from cache. These local timings describe a hot cache, and real query diversity can change the outcome substantially.

City data comes from [GeoNames](https://www.geonames.org/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Atlas adds localized country names, aliases and ranking metadata.
