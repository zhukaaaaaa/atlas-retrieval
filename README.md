# Atlas | Multilingual retrieval lab

[**Live demo on AWS**](https://13.127.46.229/) · [Deployed source](https://github.com/zhukaaaaaa/atlas-retrieval/tree/9173c70d741c89bf63be75df271d25bd5f7d12fb)

Try `Алматы Қазақстан` and switch between Hybrid, BM25 and MiniLM to compare rankings. The demo uses BM25 over 234,908 city records and MiniLM embeddings for the 5,000 most populous cities. It runs in Docker on Amazon EC2 behind Nginx with HTTPS.

Search city records and a small set of crawled pages in English, Russian and Kazakh. Compare the candidate ranks behind each hybrid result in the browser or fetch the text through a local JSON API.

## Reproduce the demo

Python 3.13 with SQLite FTS5. Run from this directory in a virtual environment.

    python -m pip install -r requirements.txt
    python model.py
    python crawl.py https://docs.python.org/3/ 4
    python build.py
    python dense.py
    python -m unittest
    python evaluate.py
    python app.py

Open http://127.0.0.1:8765/ or call GET /search?q=Almaty&mode=hybrid&k=5 and GET /contents/140519 using an ID returned by search. Modes: bm25, dense, hybrid. k ranges from 1 to 50. IDs are local to each build. Stop the server before rebuilding and always regenerate vectors after build.py.

## Design

- GeoNames via geonamescache, population threshold 500. Babel supplies translated country names. Alternate place names support different scripts. Population and capital labels reflect the dataset snapshot and can be stale.
- Optional bounded breadth-first HTML crawl. Trusted single origin, no redirects, robots.txt checks, minimum one second between requests, exact text deduplication. Each successful run replaces the previous page sample. Live pages can change.
- SQLite FTS5 BM25 searches titles, descriptions and aliases (weights 6/1/2). Query tokens use OR, without morphological analysis.
- Quantized multilingual MiniLM on CPU. Mean pooling, L2 normalization and exhaustive cosine similarity over the 5,000 most populous city records plus crawled pages. Text is truncated to 64 tokens. Run python dense.py 250000 to expand coverage at higher compute and memory cost.
- Hybrid uses reciprocal rank fusion over two top-60 lists with constant 12. Dense-only matches for unrelated queries can be weak. No relevance cutoff.

## Local experiment

234,908 city records and 3 Python documentation pages. 5,003 dense vectors. One warmup per mode then 18 sequential in-process queries. See results.json for individual ranks and times.

| Mode | Recall@10 | nDCG@10 | Median ms | p95 ms |
|---|---:|---:|---:|---:|
| BM25 | .333 | .333 | 8.25 | 68.82 |
| MiniLM | .722 | .694 | 4.57 | 7.50 |
| Hybrid | .833 | .662 | 9.22 | 53.78 |

Fusion returned the target in 15 of 18 top tens, but ranked some hits lower than MiniLM. The dataset contains six city targets with three language variants each and one relevant GeoNames ID per query. All targets are in the dense subset. This favors dense retrieval. The modes search different candidate pools. With only 18 measurements p95 is the maximum. These are smoke tests, not production estimates. Next experiment: compare identical candidate pools and add independently judged queries covering smaller towns and web pages.

SQLite and vectors occupy 98,537,554 bytes. With model and tokenizer the runtime files total 233,928,593 bytes. At an illustrative USD 0.10 per decimal GB per month this is USD 0.0234/month for one copy, excluding backups, source data, compute and traffic.

## Sources

[GeoNames](https://www.geonames.org/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), reformatted with localized country names and aliases. [Python documentation](https://docs.python.org/3/) sampled at build time. [MiniLM ONNX weights](https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2). Generated data and weights are excluded from Git.
