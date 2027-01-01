# Atlas · Multilingual search

Search 234,908 cities in Kazakh, Russian and English. Atlas shows how lexical matching, multilingual embeddings and a second ranking pass change the results for the same query.

[**Try the AWS demo**](https://13.127.46.229/) · [Run the experiments](EXPERIMENTS.md) · [Load test](monitoring/direct_results.svg) · [Release checks](RELEASE.md)

[Architecture](#architecture) | [Engineering note: why Taza outranked Kostanay](KAZAKH_SEARCH.md)

Try [Almaty with reranking](https://13.127.46.229/search?q=Almaty&mode=rerank&k=1) or search for `столица Франции` in Hybrid mode. Redis and monitoring run locally.

## Kazakh city queries

For queries like `Қостанай қаласы`, a generic word can outweigh the city name. Taza has the alias `Таза қаласы`. The updated search checks for a single Cyrillic name followed by `қаласы` and pins a match only when exactly one GeoNames row contains the name token in its title or aliases. Ambiguous matches keep the original ranking. BM25 and Dense remain unchanged.

| Correct city at rank one | Before | After |
|---|---:|---:|
| Hybrid | 25/39 | 33/39 |
| Adaptive | 31/39 | 36/39 |
| Rerank | 26/39 | 31/39 |

These local regression checks combine 15 development queries and 24 previously evaluated city queries. They do not estimate accuracy on new traffic. With the local index and cross-encoder ready, run `python evaluate_kk.py` and compare the output to [before](kk_before.json) and [after](kk_after.json). Each rank is the position of the target GeoNames URL in the first ten results. A null rank means the target was absent.

## Architecture

![Atlas request path from Nginx through retrieval, location matching and optional reranking](architecture.svg)

The diagram follows the hybrid path. BM25 and MiniLM also run independently. Adaptive skips the cross-encoder for pinned matches and when all query tokens occur in the leading document. On overload it returns the initial order with `fallback=hybrid` and skips the cache write.

## Earlier comparison on unseen cities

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
