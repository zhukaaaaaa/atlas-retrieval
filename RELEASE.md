# Atlas · Release checks

## Previous deployment baseline

The [public EC2 demo](https://13.127.46.229/) ran commit `1d07b9f` with the cross-encoder enabled and Redis disabled. [GitHub Actions](https://github.com/zhukaaaaaa/atlas-retrieval/actions/runs/53126981176) built the default Docker image, ran 22 tests and completed 30 benchmark requests without errors.

After deployment, HTTPS checks returned 200 for the homepage, readiness probe and all three search examples. Rerank returned Almaty first for `Almaty`, and Hybrid returned Paris first for `столица Франции`. Both Adaptive and Rerank returned Kostanay second for `Қостанай қаласы` with `k=10`. The reason for the difference from the local ranking is still unknown.

## Local verification

The Kazakh ranking update passed 26 tests locally. The [39-query experiment](KAZAKH_SEARCH.md) reproduced the saved after-ranks. The following checks describe the earlier baseline.

- Installed the pinned dependencies into a new Python 3.13 virtual environment on Windows x64. `python -m pip check` reported no broken requirements.
- Ran 24 tests with the existing index and local model files. The suite passed with default settings and with Redis and the reranker enabled. It covers ranking, queue admission, score splitting, cache bypass, HTTP headers, input bounds and metrics privacy.
- Ran pip-audit on the 36 Python packages resolved for Windows. It returned no known advisories or skipped packages at review time. This is a point-in-time check of Python distributions. It does not cover the OS, optional Windows executables, container base image or weights.
- Ran Bandit on the service, index builder, collector and model loaders. All three findings were reviewed. The two padding tokens and the tokenizer field name `type_ids` are model configuration.
- Checked the public demo's readiness endpoint and an Almaty search. Checked the local Kostanay example in each ranking mode.

## Recheck before deployment

Run in a clean Python 3.13 environment with the data prepared as in [the guide](EXPERIMENTS.md).

```sh
python -m pip check
python -m unittest -v
docker build -t atlas:review .
docker run --rm atlas:review python -m unittest -v
```

To repeat the package audit, freeze the clean application environment before installing audit tools. Run pip-audit from a separate tools environment against that resolved list. Repeat for the target Linux environment. Recheck the base image and any optional services independently.

## Deployment boundaries

- Only expose the search service through a TLS reverse proxy with rate limits. Keep metrics, Grafana, Prometheus and Redis on loopback. The Windows launcher grants anonymous read access to Grafana and uses an unauthenticated Redis instance with a restricted command set. Use a trusted machine.
- Redis responses live for 120 seconds. Cache keys contain a hash of the search parameters. The cache still holds result data. A hash alone does not make common queries anonymous.
- The optional crawler is a command-line utility for trusted origins. Never connect it to an HTTP request parameter.
- Verify disk, CPU, memory, billing and retention before enabling the optional model or monitoring in a hosted environment. The local k6 report cannot predict hosted latency.
- Run `pwsh -File monitoring/stop.ps1` to stop services started by the local launcher. Downloaded assets and logs remain under the ignored data directory.

## Source package

The review archive excludes the Git database, local service files, model binaries, the search index and virtual environments. Apply the source tree on a review branch from the current upstream revision. Check the diff and CI before merging. No distribution license for the original project code was added.
