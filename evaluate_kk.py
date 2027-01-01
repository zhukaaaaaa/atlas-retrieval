"""Record one-based ranks on the fixed Kazakh regression set."""
import csv
import json
from pathlib import Path

from app import CrossEncoder, Search
from evaluate_rerank import CASES

MODES = ("hybrid", "adaptive", "rerank")


def queries():
    for target, _, _, query in CASES:
        yield str(target), query
    with Path("city_holdout.tsv").open(encoding="utf8", newline="") as source:
        for target, _, _, query in csv.reader(source, delimiter="\t"):
            yield target, query


def main():
    engine = Search(reranker=CrossEncoder())
    rows = []
    for target, query in queries():
        row = {"query": query, "target": target}
        for mode in MODES:
            hits = engine.query(query, mode, 10)["results"]
            row[mode] = next((i for i, hit in enumerate(hits, 1)
                              if hit["url"] == f"https://www.geonames.org/{target}/"), None)
        rows.append(row)
    Path("kk_run.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
    for mode in MODES:
        print(mode, "first", sum(row[mode] == 1 for row in rows),
              "top ten", sum(row[mode] is not None for row in rows), "of", len(rows))


if __name__ == "__main__":
    main()
